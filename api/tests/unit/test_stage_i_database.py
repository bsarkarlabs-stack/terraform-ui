"""Stage I managed database, roles, and TLS (SI-2 to SI-4).

Covers T-SI-05 to T-SI-09. Managed PostgreSQL and its KMS key are owner decisions (OD-01, OD-02, OD-08, OD-12), so
these tests are contract specs: each imports the Stage I helper it needs and fails until the helper is built.
No AWS calls, no network.
"""

from __future__ import annotations

from pathlib import Path

import pytest


@pytest.mark.xfail(strict=True, reason="T-SI-05 not implemented")
def test_migration_round_trip_runs_through_the_migration_role_only() -> None:
    from app.ops.managed_db import migration_round_trip  # SI-2.4, not built

    steps = migration_round_trip(role="sbe_owner")
    assert steps == ["upgrade head", "downgrade base", "upgrade head"]


@pytest.mark.xfail(strict=True, reason="T-SI-06 not implemented")
def test_restore_drill_matches_source_row_counts_and_audit_rows_within_recovery_targets() -> None:
    from app.ops.managed_db import restore_drill  # SI-2.5, not built

    report = restore_drill(source="managed", target="restore-check")
    assert report.row_counts_match is True
    assert report.audit_rows_match is True
    assert report.within_recovery_targets is True  # targets from OD-12


@pytest.mark.xfail(strict=True, reason="T-SI-07 not implemented")
def test_application_role_has_no_ddl_and_the_api_refuses_an_owner_role() -> None:
    from app.startup_checks import StartupRefusedError, check_database_role  # SI-3.4, not built

    with pytest.raises(StartupRefusedError):
        check_database_role(role="sbe_owner", privileges=frozenset({"DDL", "OWNER"}))
    with pytest.raises(StartupRefusedError):
        check_database_role(role="sbe_app", privileges=frozenset({"DDL"}))
    check_database_role(role="sbe_app", privileges=frozenset())  # the expected application role starts


@pytest.mark.xfail(strict=True, reason="T-SI-08 not implemented")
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


@pytest.mark.xfail(strict=True, reason="T-SI-09 not implemented")
def test_storage_and_backup_encryption_flags_are_recorded_as_status_only() -> None:
    from app.ops.encryption_status import encryption_status  # SI-4.3 and SI-4.5, not built

    status = encryption_status(managed_database_ref="secret://sbe/database")
    assert status == {"storage_encrypted": True, "backup_encrypted": True}
    assert "arn:" not in repr(status)  # no ARNs, account IDs or hostnames in the record
