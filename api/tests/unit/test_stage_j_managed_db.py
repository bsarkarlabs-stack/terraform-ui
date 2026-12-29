"""Stage J.3 (managed PostgreSQL with TLS and verified certificate): T-J3-01 and T-J3-02.

Source: docs/design/stage-j-plan.md (section 3, rows T-J3-01 and T-J3-02) and .claude/tasks/leads/lead-stage-j.md.
Strict xfail: app/db/engine.py accepts any URL today, and there is no managed-database setting yet.
No real managed instance: the URLs below are invented hosts and nothing connects.
"""

from __future__ import annotations

import pytest

XFAIL_REASON = "J.3 not implemented; no phase file"

MANAGED_HOST = "managed-db.example.internal"
SENTINEL_PASSWORD = "SENTINEL-MANAGED-DB-PASSWORD"  # noqa: S105 - sentinel value, not a credential


@pytest.mark.xfail(strict=True, reason=XFAIL_REASON)
def test_t_j3_01_managed_connection_without_verified_tls_is_refused() -> None:
    # T-J3-01: the API refuses a managed database connection without TLS, or with an unverified server certificate.
    # The verified case (verify-full with a CA file) must still be accepted, so a refuse-everything build fails here.
    from app.db.engine import make_engine

    no_tls = f"postgresql+psycopg://sbe_app:{SENTINEL_PASSWORD}@{MANAGED_HOST}:5432/sbe?sslmode=disable"
    unverified = f"postgresql+psycopg://sbe_app:{SENTINEL_PASSWORD}@{MANAGED_HOST}:5432/sbe?sslmode=require"
    verified = (
        f"postgresql+psycopg://sbe_app:{SENTINEL_PASSWORD}@{MANAGED_HOST}:5432/sbe"
        "?sslmode=verify-full&sslrootcert=/etc/ssl/certs/managed-ca.pem"
    )

    with pytest.raises(ValueError):
        make_engine(no_tls)
    with pytest.raises(ValueError):
        make_engine(unverified)
    assert make_engine(verified) is not None


@pytest.mark.xfail(strict=True, reason=XFAIL_REASON)
def test_t_j3_02_migrations_go_up_and_down_on_a_clean_instance_with_runtime_role() -> None:
    # T-J3-02: migrations go up and down on a clean PostgreSQL instance with the runtime role (no DDL for sbe_app).
    # This needs a live PostgreSQL instance, so it cannot run in the unit tree. It stays a strict xfail here and must
    # move to api/tests/db when J.3 is built. Failing explicitly keeps it from passing silently.
    pytest.fail("T-J3-02 needs a clean PostgreSQL instance and the runtime role; no unit seam (move to api/tests/db)")
