"""Regional instance type reference catalog (GAP-6 rework, owner approval in docs/decisions.md). Business rules only.

- A refresh is at most one attempt per region in 24 hours. The slot is claimed in one atomic UPDATE before AWS is
  called, so two runs cannot both refresh, and a failed attempt also uses the slot (no retry storm).
- A successful refresh upserts the current-generation names of the region. A name that was not seen in this refresh is
  marked stale. A failed refresh keeps every last good row and marks them stale; it never deletes anything.
- Search is paginated and case-insensitive over the name and the family. Default page 25, maximum 100.
- The catalog is reference data. It holds no inventory row and no project data (see app/db/inventory.py).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Final

from sqlalchemy import Connection, Engine, and_, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.db.inventory import instance_type_catalog, instance_type_refresh_state
from app.integrations.aws_discovery import (
    CatalogResult,
    DiscoveryConfigError,
    InstanceTypeEntry,
)
from app.integrations.interfaces import NotConfiguredError

REFRESH_INTERVAL: Final = timedelta(hours=24)
DEFAULT_PAGE_SIZE: Final = 25
MAX_PAGE_SIZE: Final = 100
CONSTRAINT_UPSERT: Final = "uq_instance_type_catalog_region_name"

# (read_role_ref, region) -> the catalog read. The default reads AWS; tests pass a stub.
CatalogCollector = Callable[[str | None, str], CatalogResult]


@dataclass(frozen=True)
class CatalogItem:
    name: str
    family: str
    current_generation: bool
    stale: bool
    observed_at: datetime


@dataclass(frozen=True)
class CatalogPage:
    region: str
    status: str  # never, fresh or stale
    refreshed_at: datetime | None  # the last successful refresh
    page: int
    page_size: int
    total: int
    items: tuple[CatalogItem, ...]


def claim_refresh(engine: Engine, region: str, now: datetime) -> bool:
    """Take the refresh slot of one region. True only when no attempt happened in the last 24 hours."""
    with engine.begin() as conn:
        conn.execute(
            pg_insert(instance_type_refresh_state)
            .values(region=region, status="never")
            .on_conflict_do_nothing(index_elements=["region"])
        )
        claimed = conn.execute(
            update(instance_type_refresh_state)
            .where(
                instance_type_refresh_state.c.region == region,
                or_(
                    instance_type_refresh_state.c.last_attempt_at.is_(None),
                    instance_type_refresh_state.c.last_attempt_at <= now - REFRESH_INTERVAL,
                ),
            )
            .values(last_attempt_at=now)
            .returning(instance_type_refresh_state.c.region)
        ).first()
    return claimed is not None


def _record_success(conn: Connection, region: str, entries: tuple[InstanceTypeEntry, ...], now: datetime) -> None:
    rows = [
        {
            "region": region,
            "name": entry.name,
            "family": entry.family,
            "current_generation": True,
            "stale": False,
            "observed_at": now,
        }
        for entry in entries
    ]
    insert_stmt = pg_insert(instance_type_catalog).values(rows)
    conn.execute(
        insert_stmt.on_conflict_do_update(
            constraint=CONSTRAINT_UPSERT,
            set_={
                "family": insert_stmt.excluded.family,
                "current_generation": True,
                "stale": False,
                "observed_at": insert_stmt.excluded.observed_at,
            },
        )
    )
    names = [entry.name for entry in entries]
    conn.execute(
        update(instance_type_catalog)
        .where(instance_type_catalog.c.region == region, instance_type_catalog.c.name.not_in(names))
        .values(stale=True)
    )
    conn.execute(
        update(instance_type_refresh_state)
        .where(instance_type_refresh_state.c.region == region)
        .values(status="fresh", last_success_at=now, error_code=None)
    )


def _record_failure(conn: Connection, region: str, error_code: str) -> None:
    conn.execute(update(instance_type_catalog).where(instance_type_catalog.c.region == region).values(stale=True))
    conn.execute(
        update(instance_type_refresh_state)
        .where(instance_type_refresh_state.c.region == region)
        .values(status="stale", error_code=error_code[:64])
    )


def refresh_catalog(
    engine: Engine,
    region: str,
    *,
    read_role_ref: str | None,
    collect: CatalogCollector,
    now: datetime | None = None,
) -> str:
    """Refresh one region's catalog once per 24 hours. Returns "skipped", "refreshed" or "failed". Never raises for an
    AWS or configuration problem: the failure is recorded as a short code and the last good rows stay, marked stale."""
    moment = now or datetime.now(UTC)
    if not claim_refresh(engine, region, moment):
        return "skipped"
    try:
        result = collect(read_role_ref, region)
    except NotConfiguredError:
        result = CatalogResult("failed", "NotConfigured", ())
    except DiscoveryConfigError:
        result = CatalogResult("failed", "InvalidConfig", ())
    except Exception:  # any other failure is recorded by code only, never by message
        result = CatalogResult("failed", "InternalError", ())
    with engine.begin() as conn:
        if result.status == "succeeded" and result.entries:
            _record_success(conn, region, result.entries, moment)
            return "refreshed"
        _record_failure(conn, region, result.error_code or "UnknownError")
    return "failed"


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _conditions(region: str, query: str | None) -> list[Any]:
    table = instance_type_catalog
    conditions: list[Any] = [table.c.region == region]
    if query:
        pattern = f"%{_escape_like(query.lower())}%"
        conditions.append(
            or_(
                func.lower(table.c.name).like(pattern, escape="\\"),
                func.lower(table.c.family).like(pattern, escape="\\"),
            )
        )
    return conditions


def search_catalog(
    conn: Connection,
    region: str,
    *,
    query: str | None = None,
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
) -> CatalogPage:
    """One page of the catalog for a region, filtered by name or family (case-insensitive), ordered by name."""
    size = min(max(page_size, 1), MAX_PAGE_SIZE)
    number = max(page, 1)
    table = instance_type_catalog
    conditions = _conditions(region, query)
    total = int(conn.execute(select(func.count()).select_from(table).where(and_(*conditions))).scalar_one())
    rows = conn.execute(
        select(
            table.c.name,
            table.c.family,
            table.c.current_generation,
            table.c.stale,
            table.c.observed_at,
        )
        .where(and_(*conditions))
        .order_by(table.c.name)
        .offset((number - 1) * size)
        .limit(size)
    ).all()
    state = conn.execute(
        select(instance_type_refresh_state.c.status, instance_type_refresh_state.c.last_success_at).where(
            instance_type_refresh_state.c.region == region
        )
    ).first()
    return CatalogPage(
        region=region,
        status=str(state.status) if state is not None else "never",
        refreshed_at=state.last_success_at if state is not None else None,
        page=number,
        page_size=size,
        total=total,
        items=tuple(
            CatalogItem(
                name=row.name,
                family=row.family,
                current_generation=bool(row.current_generation),
                stale=bool(row.stale),
                observed_at=row.observed_at,
            )
            for row in rows
        ),
    )
