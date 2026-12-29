"""GAP-6 rework on real PostgreSQL 16 (owner approval, docs/decisions.md): regional instance types are a reference
catalog, not inventory.

- No inventory row is stored for an instance type, even when a discovery run reads the catalog.
- The catalog is searched with pagination (default 25, maximum 100) over the name and the family.
- A region is refreshed at most once per 24 hours. A failed refresh keeps the last good rows and marks them stale.
- The route is project scoped (another project is 404) and read-only.
- Migration 0004h removes instance_type from the inventory check, and its downgrade restores the 0004g check.

Stubs only: the catalog collector and the inventory collector are functions passed in. No AWS call.
"""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, insert, select
from sqlalchemy.exc import IntegrityError

from app.db.inventory import discovery_runs, instance_type_catalog, inventory_items
from app.db.schema import aws_accounts, targets
from app.integrations.aws_discovery import AwsDiscoveryResult, CatalogResult, CollectorOutcome, InstanceTypeEntry
from app.services.instance_type_catalog import refresh_catalog, search_catalog
from app.services.inventory import execute_run
from tests.db.helpers import uid
from tests.db.stage_b_support import make_project, make_user
from tests.db.test_stage_c_api import _client

API_ROOT = Path(__file__).resolve().parents[2]
NOW = datetime(2026, 12, 29, 12, 0, tzinfo=UTC)


def _region() -> str:
    """A fresh region label per test (the catalog is shared reference data). It matches the AWS region format."""
    letters = "".join(chr(ord("a") + int(char, 16) % 26) for char in uuid.uuid4().hex[:8])
    return f"ca-{letters}-1"


def _entries(*names: str) -> tuple[InstanceTypeEntry, ...]:
    return tuple(InstanceTypeEntry(name, name.split(".", 1)[0]) for name in names)


def _succeeding(*names: str) -> Any:
    entries = _entries(*names)

    def collect(read_role_ref: str | None, region: str) -> CatalogResult:
        return CatalogResult("succeeded", None, entries)

    return collect


def _failing(code: str) -> Any:
    def collect(read_role_ref: str | None, region: str) -> CatalogResult:
        return CatalogResult("failed", code, ())

    return collect


def test_gap6_refresh_stores_the_catalog_and_search_matches_name_or_family_case_insensitively(
    app_engine: Engine,
) -> None:
    region = _region()

    outcome = refresh_catalog(
        app_engine, region, read_role_ref="sbe-read", collect=_succeeding("t3.micro", "t3.small", "m7i.large"), now=NOW
    )

    assert outcome == "refreshed"
    with app_engine.connect() as conn:
        by_family = search_catalog(conn, region, query="T3")
        by_name = search_catalog(conn, region, query="m7i.l")
    assert [item.name for item in by_family.items] == ["t3.micro", "t3.small"]
    assert by_family.total == 2
    assert [item.name for item in by_name.items] == ["m7i.large"]
    assert by_family.status == "fresh"
    assert by_family.refreshed_at == NOW


def test_gap6_search_is_paginated_with_a_default_page_of_25_and_a_maximum_of_100(app_engine: Engine) -> None:
    region = _region()
    names = tuple(f"x{number:03d}.micro" for number in range(1, 121))
    refresh_catalog(app_engine, region, read_role_ref="sbe-read", collect=_succeeding(*names), now=NOW)

    with app_engine.connect() as conn:
        default = search_catalog(conn, region)
        capped = search_catalog(conn, region, page_size=500)
        second = search_catalog(conn, region, page=2, page_size=100)

    assert default.page_size == 25 and len(default.items) == 25 and default.total == 120
    assert capped.page_size == 100 and len(capped.items) == 100
    assert len(second.items) == 20 and second.items[0].name == "x101.micro"


def test_gap6_a_region_is_refreshed_at_most_once_in_24_hours(app_engine: Engine) -> None:
    region = _region()
    calls: list[str] = []

    def collect(read_role_ref: str | None, region_label: str) -> CatalogResult:
        calls.append(region_label)
        return CatalogResult("succeeded", None, _entries("t3.micro"))

    first = refresh_catalog(app_engine, region, read_role_ref="sbe-read", collect=collect, now=NOW)
    within = refresh_catalog(
        app_engine, region, read_role_ref="sbe-read", collect=collect, now=NOW + timedelta(hours=23, minutes=59)
    )
    again = refresh_catalog(
        app_engine, region, read_role_ref="sbe-read", collect=collect, now=NOW + timedelta(hours=24)
    )

    assert (first, within, again) == ("refreshed", "skipped", "refreshed")
    assert calls == [region, region]


def test_gap6_a_failed_refresh_keeps_the_last_good_rows_and_marks_them_stale(app_engine: Engine) -> None:
    region = _region()
    refresh_catalog(app_engine, region, read_role_ref="sbe-read", collect=_succeeding("t3.micro", "t3.small"), now=NOW)

    outcome = refresh_catalog(
        app_engine,
        region,
        read_role_ref="sbe-read",
        collect=_failing("RequestLimitExceeded"),
        now=NOW + timedelta(hours=25),
    )

    assert outcome == "failed"
    with app_engine.connect() as conn:
        page = search_catalog(conn, region)
    assert page.total == 2, "a failed refresh deletes nothing"
    assert page.status == "stale"
    assert all(item.stale for item in page.items)
    assert page.refreshed_at == NOW, "the last good refresh time is kept"


def test_gap6_a_name_missing_from_a_later_good_refresh_is_marked_stale(app_engine: Engine) -> None:
    region = _region()
    refresh_catalog(app_engine, region, read_role_ref="sbe-read", collect=_succeeding("t3.micro", "t3.small"), now=NOW)

    refresh_catalog(
        app_engine,
        region,
        read_role_ref="sbe-read",
        collect=_succeeding("t3.micro"),
        now=NOW + timedelta(hours=48),
    )

    with app_engine.connect() as conn:
        page = search_catalog(conn, region)
    stale = {item.name: item.stale for item in page.items}
    assert stale == {"t3.micro": False, "t3.small": True}
    assert page.status == "fresh"


def test_gap6_an_unexpected_collector_error_is_recorded_as_a_short_code_and_keeps_the_cache(app_engine: Engine) -> None:
    region = _region()
    refresh_catalog(app_engine, region, read_role_ref="sbe-read", collect=_succeeding("t3.micro"), now=NOW)

    def broken(read_role_ref: str | None, region_label: str) -> CatalogResult:
        raise RuntimeError("secret detail that must never be stored")

    outcome = refresh_catalog(
        app_engine, region, read_role_ref="sbe-read", collect=broken, now=NOW + timedelta(hours=25)
    )

    assert outcome == "failed"
    with app_engine.connect() as conn:
        page = search_catalog(conn, region)
    assert page.total == 1 and page.items[0].stale is True


def test_gap6_a_discovery_run_reads_the_catalog_but_stores_no_instance_type_inventory_row(app_engine: Engine) -> None:
    project = make_project(app_engine)
    region = _region()
    with app_engine.begin() as conn:
        account_id = conn.execute(
            insert(aws_accounts)
            .values(
                project_id=project["id"],
                label=f"acct-{uid()}",
                environment="uat",
                account_ref="acct-ref-gap6",
                read_role_ref="sbe-read",
                connection_status="unverified",
                status="active",
            )
            .returning(aws_accounts.c.id)
        ).scalar_one()
        target_id = conn.execute(
            insert(targets)
            .values(
                project_id=project["id"],
                aws_account_id=account_id,
                key=f"target-{uid()}",
                label="Catalog run",
                environment="uat",
                region_label=region,
            )
            .returning(targets.c.id)
        ).scalar_one()
        run_id = conn.execute(
            insert(discovery_runs)
            .values(
                project_id=project["id"],
                target_id=target_id,
                account_ref="acct-ref-gap6",
                region=region,
                kind="aws",
                status="running",
                idempotency_key=f"gap6-{uid()}",
                requested_by="seed",
                item_count=0,
                started_at=NOW,
            )
            .returning(discovery_runs.c.id)
        ).scalar_one()

    inventory_calls: list[str] = []
    catalog_calls: list[tuple[str | None, str]] = []

    def inventory(read_role_ref: str | None, region_label: str) -> AwsDiscoveryResult:
        inventory_calls.append(region_label)
        outcomes = (CollectorOutcome("vpc", True, 1, 0, None),)
        return AwsDiscoveryResult(status="succeeded", error_code=None, items=(), outcomes=outcomes)

    def catalog(read_role_ref: str | None, region_label: str) -> CatalogResult:
        catalog_calls.append((read_role_ref, region_label))
        return CatalogResult("succeeded", None, _entries("t3.micro", "m7i.large"))

    execute_run(app_engine, uuid.UUID(str(run_id)), collect=inventory, source=lambda: None, catalog_collect=catalog)

    assert catalog_calls == [("sbe-read", region)]
    with app_engine.connect() as conn:
        instance_rows = conn.execute(
            select(inventory_items.c.id).where(
                inventory_items.c.target_id == target_id, inventory_items.c.resource_type == "instance_type"
            )
        ).all()
        catalog_rows = conn.execute(
            select(instance_type_catalog.c.name).where(instance_type_catalog.c.region == region)
        ).all()
    assert instance_rows == []
    assert {row.name for row in catalog_rows} == {"t3.micro", "m7i.large"}


def test_gap6_a_run_without_a_read_role_does_not_touch_the_catalog(app_engine: Engine) -> None:
    project = make_project(app_engine)
    region = _region()
    with app_engine.begin() as conn:
        target_id = conn.execute(
            insert(targets)
            .values(
                project_id=project["id"],
                key=f"target-{uid()}",
                label="No account",
                environment="uat",
                region_label=region,
            )
            .returning(targets.c.id)
        ).scalar_one()
        run_id = conn.execute(
            insert(discovery_runs)
            .values(
                project_id=project["id"],
                target_id=target_id,
                account_ref="acct-none",
                region=region,
                kind="aws",
                status="running",
                idempotency_key=f"gap6-{uid()}",
                requested_by="seed",
                item_count=0,
                started_at=NOW,
            )
            .returning(discovery_runs.c.id)
        ).scalar_one()
    catalog_calls: list[str] = []

    def inventory(read_role_ref: str | None, region_label: str) -> AwsDiscoveryResult:
        outcomes = (CollectorOutcome("vpc", True, 1, 0, None),)
        return AwsDiscoveryResult(status="succeeded", error_code=None, items=(), outcomes=outcomes)

    def catalog(read_role_ref: str | None, region_label: str) -> CatalogResult:
        catalog_calls.append(region_label)
        return CatalogResult("succeeded", None, _entries("t3.micro"))

    execute_run(app_engine, uuid.UUID(str(run_id)), collect=inventory, source=lambda: None, catalog_collect=catalog)

    assert catalog_calls == []


def test_gap6_the_inventory_refuses_an_instance_type_row(app_engine: Engine) -> None:
    project = make_project(app_engine)
    with app_engine.begin() as conn:
        target_id = conn.execute(
            insert(targets)
            .values(
                project_id=project["id"],
                key=f"target-{uid()}",
                label="Refused",
                environment="uat",
                region_label="ca-refused-1",
            )
            .returning(targets.c.id)
        ).scalar_one()
        run_id = conn.execute(
            insert(discovery_runs)
            .values(
                project_id=project["id"],
                target_id=target_id,
                account_ref="acct-none",
                region="ca-refused-1",
                kind="aws",
                status="succeeded",
                idempotency_key=f"gap6-{uid()}",
                requested_by="seed",
                item_count=0,
                started_at=NOW,
                finished_at=NOW,
            )
            .returning(discovery_runs.c.id)
        ).scalar_one()

    with pytest.raises(IntegrityError) as excinfo:
        with app_engine.begin() as conn:
            conn.execute(
                insert(inventory_items).values(
                    project_id=project["id"],
                    target_id=target_id,
                    account_ref="acct-none",
                    region="ca-refused-1",
                    resource_type="instance_type",
                    identifier="t3.micro",
                    source_status="ok",
                    deployment_status="not_deployed",
                    ownership_status="unmanaged",
                    observed_run_id=run_id,
                    observed_at=NOW,
                )
            )
    assert "ck_inventory_items_resource_type" in str(excinfo.value.orig)


def test_gap6_route_searches_the_catalog_for_a_member_and_keeps_the_project_scope(
    app_engine: Engine, tmp_path: Path
) -> None:
    project = make_project(app_engine)
    viewer = make_user(app_engine, project, "viewer")
    region = _region()
    refresh_catalog(app_engine, region, read_role_ref="sbe-read", collect=_succeeding("t3.micro", "t3.small"), now=NOW)
    client = _client(tmp_path, app_engine, viewer["login"])

    response = client.get(
        f"/api/v1/projects/{project['slug']}/instance-types", params={"region": region, "q": "t3", "page_size": 1}
    )
    other = make_project(app_engine)
    cross = client.get(f"/api/v1/projects/{other['slug']}/instance-types", params={"region": region})

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"] == 2 and body["page_size"] == 1 and len(body["items"]) == 1
    assert body["status"] == "fresh"
    assert cross.status_code == 404


def test_gap6_route_refuses_a_bad_region_an_oversize_page_and_a_literal_wildcard_matches_nothing(
    app_engine: Engine, tmp_path: Path
) -> None:
    project = make_project(app_engine)
    viewer = make_user(app_engine, project, "viewer")
    region = _region()
    refresh_catalog(app_engine, region, read_role_ref="sbe-read", collect=_succeeding("t3.micro"), now=NOW)
    client = _client(tmp_path, app_engine, viewer["login"])
    path = f"/api/v1/projects/{project['slug']}/instance-types"

    bad_region = client.get(path, params={"region": "not a region"})
    oversize = client.get(path, params={"region": region, "page_size": 101})
    wildcard = client.get(path, params={"region": region, "q": "%"})

    assert bad_region.status_code == 400
    assert bad_region.json()["detail"]["field"] == "region"
    assert oversize.status_code == 400
    assert wildcard.status_code == 200 and wildcard.json()["total"] == 0


def test_gap6_migration_0004h_removes_the_instance_type_check_and_downgrade_restores_it(
    owner_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DATABASE_URL_MIGRATE", os.environ["TEST_OWNER_DATABASE_URL"])
    cfg = Config(str(API_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_ROOT / "migrations"))
    cfg.set_main_option("path_separator", "os")
    project = make_project(owner_engine)
    with owner_engine.begin() as conn:
        target_id = conn.execute(
            insert(targets)
            .values(
                project_id=project["id"],
                key=f"target-{uid()}",
                label="Migration",
                environment="uat",
                region_label="ca-migrate-1",
            )
            .returning(targets.c.id)
        ).scalar_one()
        run_id = conn.execute(
            insert(discovery_runs)
            .values(
                project_id=project["id"],
                target_id=target_id,
                account_ref="acct-none",
                region="ca-migrate-1",
                kind="aws",
                status="succeeded",
                idempotency_key=f"gap6-{uid()}",
                requested_by="seed",
                item_count=0,
                started_at=NOW,
                finished_at=NOW,
            )
            .returning(discovery_runs.c.id)
        ).scalar_one()

    def insert_instance_type() -> None:
        with owner_engine.begin() as conn:
            conn.execute(
                insert(inventory_items).values(
                    project_id=project["id"],
                    target_id=target_id,
                    account_ref="acct-none",
                    region="ca-migrate-1",
                    resource_type="instance_type",
                    identifier="t3.micro",
                    source_status="ok",
                    deployment_status="not_deployed",
                    ownership_status="unmanaged",
                    observed_run_id=run_id,
                    observed_at=NOW,
                )
            )

    command.downgrade(cfg, "0004g")
    insert_instance_type()  # 0004g allows the type again

    command.upgrade(cfg, "head")
    with owner_engine.connect() as conn:
        left = conn.execute(
            select(inventory_items.c.id).where(inventory_items.c.resource_type == "instance_type")
        ).all()
    assert left == [], "the upgrade removes instance_type rows"
    with pytest.raises(IntegrityError):
        insert_instance_type()
