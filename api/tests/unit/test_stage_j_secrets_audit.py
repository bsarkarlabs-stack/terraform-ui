"""Stage J.4 (encryption review and key rotation for the managed database): T-J4-01.

Source: docs/design/stage-j-plan.md (section 3, row T-J4-01) and .claude/tasks/leads/lead-stage-j.md.
The row says PostgreSQL and log capture. The audit detail path is a unit seam, so the check runs here on
app/services/audit.py. It was a strict xfail while clean_detail kept any short string on an allow-listed key. The
Stage I03 audit scrub (clean_detail and record redact via app.security.redaction) now answers it, so the marker is
removed and the test runs as a normal passing test. Coverage of the same rule: tests/unit/test_stage_j_02_fake_oidc.py.
"""

from __future__ import annotations

SENTINEL_DB_PASSWORD = "SENTINEL-DB-PASSWORD-7f3a91"  # noqa: S105 - sentinel value, not a credential


def test_t_j4_01_audit_output_contains_no_database_credential() -> None:
    # T-J4-01: audit output contains no database credential or secret pattern (scan of sentinel values).
    # A connection URL that carries the password is passed as a detail value, as a careless caller might do.
    from app.services.audit import clean_detail

    credential_url = f"postgresql+psycopg://sbe_app:{SENTINEL_DB_PASSWORD}@managed-db.example.internal/sbe"
    audit_detail = clean_detail({"reason": credential_url, "code": "db_connect"})

    assert SENTINEL_DB_PASSWORD not in repr(audit_detail)
