"""Migration round trip and restore check for I02-A.

Neither function returns a pass without running a check against a real PostgreSQL database.

- migration_round_trip runs upgrade head, downgrade base and upgrade head with Alembic against the URL it is given (or
  DATABASE_URL_MIGRATE). With no URL it reports NOT_RUN and runs nothing. Downgrade base drops the schema, so the round
  trip runs only with allow_destructive=True; otherwise it reports REFUSED before any connection is made. The caller
  must pass a disposable database. The container test (tests/db/test_migration_roundtrip.py) passes its own disposable
  test database with allow_destructive=True.
- restore_drill compares row counts of fixed tables between a source database and a restored target database (both
  URLs come from the arguments or from RESTORE_DRILL_SOURCE_URL and RESTORE_DRILL_TARGET_URL). It does not restore the
  data itself; the restore is the runbook step. Recovery-time targets (OD-12) are not measured here, so
  within_recovery_targets stays None.

Connection URLs are never printed or returned. Error reports carry only the exception type name.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import MetaData, Table, create_engine, func, select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

MIGRATE_URL_ENV = "DATABASE_URL_MIGRATE"
# migrations/env.py reads this config attribute before the environment variable.
ALEMBIC_URL_ATTRIBUTE = "database_url"
RESTORE_SOURCE_ENV = "RESTORE_DRILL_SOURCE_URL"
RESTORE_TARGET_ENV = "RESTORE_DRILL_TARGET_URL"
ROUND_TRIP_STEPS: tuple[str, ...] = ("upgrade head", "downgrade base", "upgrade head")
# Tables whose row counts must match after a restore. audit_events is compared on its own as well.
RESTORE_TABLES: tuple[str, ...] = ("projects", "targets", "requests", "leases", "audit_events")
_MIGRATION_ROLES = frozenset({"sbe_owner"})
_API_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class RoundTripReport:
    status: str  # PASS, FAIL, NOT_RUN or REFUSED (destructive run without allow_destructive=True)
    steps: list[str]  # only the steps that actually completed, in order
    reason: str = ""


@dataclass(frozen=True)
class RestoreReport:
    status: str  # MATCH, MISMATCH, ERROR or NOT_RUN
    row_counts_match: bool | None
    audit_rows_match: bool | None
    within_recovery_targets: bool | None  # None: not measured here (OD-12 is an owner decision)
    reason: str = ""


def migration_round_trip(*, role: str, url: str | None = None, allow_destructive: bool = False) -> RoundTripReport:
    """Run the migration round trip. Only the migration role may run it.

    Returns NOT_RUN when no URL is configured and REFUSED when allow_destructive is not True (downgrade base drops the
    schema). Neither path connects. The URL is passed to Alembic through its config attributes, not os.environ.
    """
    if role not in _MIGRATION_ROLES:
        raise PermissionError("migration role required")
    target_url = url or os.environ.get(MIGRATE_URL_ENV)
    if not target_url:
        return RoundTripReport("NOT_RUN", [], f"{MIGRATE_URL_ENV} is not set; no round trip was executed")
    if allow_destructive is not True:
        return RoundTripReport("REFUSED", [], "destructive round trip not allowed")

    cfg = Config(str(_API_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(_API_ROOT / "migrations"))
    cfg.attributes[ALEMBIC_URL_ATTRIBUTE] = target_url
    completed: list[str] = []
    try:
        for step in ROUND_TRIP_STEPS:
            action, revision = step.split(" ", 1)
            if action == "upgrade":
                command.upgrade(cfg, revision)
            else:
                command.downgrade(cfg, revision)
            completed.append(step)
    except Exception as exc:  # the report names the error type only; the message can contain the URL
        return RoundTripReport("FAIL", completed, type(exc).__name__)
    return RoundTripReport("PASS", completed)


def restore_drill(*, source: str | None = None, target: str | None = None) -> RestoreReport:
    """Compare row counts of the source and the restored target. NOT_RUN when either URL is not configured."""
    source_url = source or os.environ.get(RESTORE_SOURCE_ENV)
    target_url = target or os.environ.get(RESTORE_TARGET_ENV)
    if not source_url or not target_url:
        return RestoreReport(
            "NOT_RUN",
            None,
            None,
            None,
            f"{RESTORE_SOURCE_ENV} and {RESTORE_TARGET_ENV} must both be set; no restore check was executed",
        )
    if source_url == target_url:
        # Comparing a database with itself proves nothing about a restore.
        return RestoreReport("ERROR", None, None, None, "source and target must be different databases")
    try:
        source_counts = _counts(source_url)
        target_counts = _counts(target_url)
    except SQLAlchemyError as exc:
        return RestoreReport("ERROR", None, None, None, type(exc).__name__)

    rows_match = source_counts == target_counts
    audit_match = source_counts["audit_events"] == target_counts["audit_events"]
    status = "MATCH" if rows_match and audit_match else "MISMATCH"
    return RestoreReport(status, rows_match, audit_match, None)


def _counts(url: str) -> dict[str, int]:
    """Row count per restore table, all read from one connection."""
    engine: Engine = create_engine(url, pool_pre_ping=True)
    try:
        metadata = MetaData()
        counts: dict[str, int] = {}
        with engine.connect() as conn:
            for name in RESTORE_TABLES:
                table = Table(name, metadata, autoload_with=conn)
                counts[name] = int(conn.execute(select(func.count()).select_from(table)).scalar_one())
        return counts
    finally:
        engine.dispose()
