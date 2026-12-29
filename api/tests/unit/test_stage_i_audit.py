"""Stage I audit retention and access (SI-5).

Covers T-SI-10 and T-SI-11. Both need the real database (the audit route and the append-only triggers run on
PostgreSQL), so the unit suite holds the contract only. The PostgreSQL versions belong in tests/db. No AWS or GitHub.
"""

from __future__ import annotations

import pytest


@pytest.mark.xfail(strict=True, reason="T-SI-10 not implemented")
def test_update_and_delete_on_audit_rows_are_refused_for_every_role() -> None:
    from app.db.audit_guard import attempt_mutations  # SI-5.2 test helper, not built

    result = attempt_mutations(table="audit_events", roles=("sbe_owner", "sbe_app"))
    assert all(outcome == "refused" for outcome in result.outcomes.values())
    assert result.rows_after == result.rows_before


@pytest.mark.xfail(strict=True, reason="T-SI-11 not implemented")
def test_audit_read_is_403_for_viewer_and_requester_and_200_for_admin_and_auditor() -> None:
    from app.testing.stage_i import client_for_role  # SI-5.3 test helper, not built

    expected = {"viewer": 403, "requester": 403, "admin": 200, "auditor": 200}
    for role, status in expected.items():
        client = client_for_role(role)
        response = client.get("/api/v1/projects/sbe/audit")
        assert response.status_code == status, role
