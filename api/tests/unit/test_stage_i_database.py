"""Stage I managed database, roles, and TLS (SI-2 to SI-4).

Covers T-SI-05 to T-SI-09. Managed PostgreSQL and its KMS key are owner decisions (OD-01, OD-02, OD-08, OD-12), so
these tests are contract specs: each imports the Stage I helper it needs and fails until the helper is built.
No AWS calls, no network.
"""

from __future__ import annotations

import socket
from collections.abc import Callable
from pathlib import Path

import pytest
from sqlalchemy.exc import OperationalError

# Reserved .invalid names: no test in this module may reach a real host. Every connection is faked.
UNREACHABLE_MIGRATE_URL = "postgresql+psycopg://u:p@round-trip.invalid:5432/disposable"
UNREACHABLE_SOURCE_URL = "postgresql+psycopg://u:p@restore-source.invalid:5432/src"
UNREACHABLE_TARGET_URL = "postgresql+psycopg://u:p@restore-target.invalid:5432/dst"


@pytest.fixture(autouse=True)
def _no_socket_opens(monkeypatch: pytest.MonkeyPatch) -> None:
    """A unit test that tries to open a socket fails at once instead of waiting for a network timeout."""

    def _blocked(self: socket.socket, *args: object, **kwargs: object) -> None:
        raise RuntimeError("unit tests must not open sockets")

    monkeypatch.setattr(socket.socket, "connect", _blocked)


def test_migration_round_trip_runs_through_the_migration_role_only(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.ops.managed_db import migration_round_trip

    monkeypatch.delenv("DATABASE_URL_MIGRATE", raising=False)
    report = migration_round_trip(role="sbe_owner")
    # No URL configured: nothing ran, and the report says so. It never lists steps that were not executed.
    assert report.status == "NOT_RUN"
    assert report.steps == []
    with pytest.raises(PermissionError):
        migration_round_trip(role="sbe_app", url=UNREACHABLE_MIGRATE_URL, allow_destructive=True)


def test_migration_round_trip_reports_a_failed_connection_without_completing_a_step(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.ops import managed_db
    from app.ops.managed_db import migration_round_trip

    monkeypatch.delenv("DATABASE_URL_MIGRATE", raising=False)

    def _unreachable_upgrade(cfg: object, revision: str) -> None:
        # The first step fails the way an unreachable server fails. Alembic is replaced, so nothing connects.
        raise OperationalError("SELECT 1", {}, Exception("connection refused"))

    monkeypatch.setattr(managed_db.command, "upgrade", _unreachable_upgrade)
    report = migration_round_trip(role="sbe_owner", url=UNREACHABLE_MIGRATE_URL, allow_destructive=True)
    assert report.status == "FAIL"
    assert report.steps == []
    assert report.reason == "OperationalError"  # the exception type name only
    assert "round-trip.invalid" not in report.reason  # the URL and its password are never echoed


def test_destructive_round_trip_is_refused_without_opt_in_and_never_connects(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.ops import managed_db
    from app.ops.managed_db import migration_round_trip

    calls: list[str] = []

    def _forbidden(name: str) -> Callable[..., None]:
        def _record(*args: object, **kwargs: object) -> None:
            calls.append(name)
            raise AssertionError(f"{name} must not run without allow_destructive=True")

        return _record

    monkeypatch.setattr(managed_db.command, "upgrade", _forbidden("upgrade"))
    monkeypatch.setattr(managed_db.command, "downgrade", _forbidden("downgrade"))
    monkeypatch.setattr(managed_db, "create_engine", _forbidden("create_engine"))

    # Explicit URL, default opt-in (False).
    report = migration_round_trip(role="sbe_owner", url=UNREACHABLE_MIGRATE_URL)
    assert report.status == "REFUSED"
    assert report.steps == []
    assert report.reason == "destructive round trip not allowed"

    # Explicit False, and a URL that only comes from DATABASE_URL_MIGRATE.
    monkeypatch.setenv("DATABASE_URL_MIGRATE", UNREACHABLE_MIGRATE_URL)
    report = migration_round_trip(role="sbe_owner", allow_destructive=False)
    assert report.status == "REFUSED"
    assert calls == []


def test_restore_drill_without_configured_databases_is_not_run_and_claims_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.ops.managed_db import restore_drill

    monkeypatch.delenv("RESTORE_DRILL_SOURCE_URL", raising=False)
    monkeypatch.delenv("RESTORE_DRILL_TARGET_URL", raising=False)
    report = restore_drill()
    assert report.status == "NOT_RUN"
    assert report.row_counts_match is None
    assert report.audit_rows_match is None
    assert report.within_recovery_targets is None  # never True without a measurement (OD-12)


def test_restore_drill_refuses_the_same_database_as_source_and_target() -> None:
    from app.ops.managed_db import restore_drill

    same = UNREACHABLE_SOURCE_URL
    report = restore_drill(source=same, target=same)
    assert report.status == "ERROR"
    assert report.row_counts_match is None


def test_restore_drill_unreachable_target_reports_error_not_a_match(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.ops import managed_db
    from app.ops.managed_db import restore_drill

    class _UnreachableEngine:
        def connect(self) -> None:
            raise OperationalError("SELECT 1", {}, Exception("connection refused"))

        def dispose(self) -> None:
            return None

    monkeypatch.setattr(managed_db, "create_engine", lambda url, **kwargs: _UnreachableEngine())
    report = restore_drill(source=UNREACHABLE_SOURCE_URL, target=UNREACHABLE_TARGET_URL)
    assert report.status == "ERROR"
    assert report.reason == "OperationalError"
    assert report.row_counts_match is None
    assert report.audit_rows_match is None


def test_application_role_has_no_ddl_and_the_api_refuses_an_owner_role() -> None:
    from app.startup_checks import StartupRefusedError, check_database_role  # SI-3.4, not built

    with pytest.raises(StartupRefusedError):
        check_database_role(role="sbe_owner", privileges=frozenset({"DDL", "OWNER"}))
    with pytest.raises(StartupRefusedError):
        check_database_role(role="sbe_app", privileges=frozenset({"DDL"}))
    check_database_role(role="sbe_app", privileges=frozenset())  # the expected application role starts


def test_plain_or_unverified_database_connection_is_refused_outside_local_development(tmp_path: Path) -> None:
    from app.db.tls import database_connect_args  # SI-4.1, not built

    ca_bundle = tmp_path / "ca.pem"
    ca_bundle.write_text("placeholder CA for the contract test", encoding="utf-8")
    with pytest.raises(ValueError, match="TLS"):
        database_connect_args(environment="production", url="postgresql://sbe_app@db/sbe?sslmode=disable")
    args = database_connect_args(
        environment="production",
        url="postgresql://sbe_app@db/sbe?sslmode=verify-full",
        ca_bundle=ca_bundle,
    )
    assert args["sslmode"] == "verify-full"


def test_local_and_test_connections_do_not_require_tls() -> None:
    from app.db.tls import database_connect_args

    local_url = "postgresql+psycopg://sbe_app@db:5432/sbe"
    assert database_connect_args(environment="local", url=local_url) == {}
    assert database_connect_args(environment="test", url=local_url) == {}


def test_verify_full_without_a_ca_bundle_is_refused_outside_local_development() -> None:
    from app.db.tls import database_connect_args

    with pytest.raises(ValueError, match="TLS"):
        database_connect_args(
            environment="production",
            url="postgresql://sbe_app@db/sbe?sslmode=verify-full",
        )


def test_local_startup_skips_tls_and_live_role_inspection() -> None:
    from datetime import timedelta

    from app.config import AppSettings
    from app.startup_checks import run_startup_checks

    settings = AppSettings(
        app_env="local",
        database_url="postgresql+psycopg://sbe_app@db:5432/sbe",
        auth_mode="none",
        dev_user_login="local-owner",
        heartbeat_timeout=timedelta(seconds=120),
        sweep_interval=timedelta(seconds=15),
        store="postgres",
    )
    run_startup_checks(settings, engine=None)


def test_startup_outside_local_requires_verify_full_and_the_ca_bundle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from datetime import timedelta

    from app.config import AppSettings
    from app.startup_checks import StartupRefusedError, run_startup_checks

    settings = AppSettings(
        app_env="production",
        database_url="postgresql+psycopg://sbe_app@db:5432/sbe?sslmode=verify-full",
        auth_mode="none",
        dev_user_login="local-owner",
        heartbeat_timeout=timedelta(seconds=120),
        sweep_interval=timedelta(seconds=15),
        store="postgres",
    )
    monkeypatch.delenv("SBE_DB_CA_BUNDLE", raising=False)
    with pytest.raises(StartupRefusedError, match="TLS"):
        run_startup_checks(settings, engine=None)

    ca_bundle = tmp_path / "ca.pem"
    ca_bundle.write_text("placeholder CA for the contract test", encoding="utf-8")
    monkeypatch.setenv("SBE_DB_CA_BUNDLE", str(ca_bundle))
    run_startup_checks(settings, engine=None)


def test_make_engine_keeps_working_for_a_local_url_without_sslmode() -> None:
    from app.db.engine import make_engine

    engine = make_engine("postgresql+psycopg://sbe_app@sbe-db.invalid:5432/sbe")
    assert engine is not None
    engine.dispose()


def test_migration_round_trip_refuses_the_runtime_role() -> None:
    from app.ops.managed_db import migration_round_trip

    with pytest.raises(PermissionError, match="migration role"):
        migration_round_trip(role="sbe_app")


@pytest.mark.xfail(strict=True, reason="T-SI-09 not implemented")
def test_storage_and_backup_encryption_flags_are_recorded_as_status_only() -> None:
    from app.ops.encryption_status import encryption_status  # SI-4.3 and SI-4.5, not built

    status = encryption_status(managed_database_ref="secret://sbe/database")
    assert status == {"storage_encrypted": True, "backup_encrypted": True}
    assert "arn:" not in repr(status)  # no ARNs, account IDs or hostnames in the record
