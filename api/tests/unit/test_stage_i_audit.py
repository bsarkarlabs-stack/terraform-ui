"""Stage I audit retention and access (SI-5).

Covers T-SI-10 and T-SI-11 against the current contract.

T-SI-10: migration 0002 grants SELECT and INSERT only on audit_events and installs append-only
triggers. Live UPDATE and DELETE refusal on PostgreSQL is in tests/db/test_audit_append_only.py
and tests/db/test_schema_constraints.py (T-B1-03).

T-SI-11: GET /api/v1/projects/{slug}/audit uses read_audit (auditor and admin). Viewer and
requester receive 403; admin and auditor receive 200. The unit run uses the real route with a
scripted connection. PostgreSQL already covers viewer 403 and auditor 200 in
tests/db/test_auth_rbac.py (T-B2-07).

No AWS or GitHub. No Stage I helper modules.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.auth.rbac import PERMISSIONS
from app.db.schema import APPEND_ONLY_TABLES
from tests.unit.test_stage_ab_a_portal import PROJECT_ID, FakeConn, as_identity, make_app

API_ROOT = Path(__file__).resolve().parents[2]
VERSIONS = API_ROOT / "migrations" / "versions"
STAGE_B = VERSIONS / "0002_stage_b_schema.py"
AUDIT_GRANT = "GRANT SELECT, INSERT ON request_events, platform_events, audit_events TO sbe_app"
AUDIT_PATH = "/api/v1/projects/demo/audit"
GRANT_ON_AUDIT = re.compile(
    r"GRANT\s+([^;]+?)\s+ON\s+([^;]*\baudit_events\b[^;]*?)\s+TO\s+sbe_app",
    re.IGNORECASE,
)


def test_update_and_delete_on_audit_rows_are_refused_for_every_role() -> None:
    """T-SI-10: audit_events is append-only. Runtime grants are SELECT and INSERT; triggers reject change."""
    assert "audit_events" in APPEND_ONLY_TABLES

    source = STAGE_B.read_text(encoding="utf-8")
    assert AUDIT_GRANT in source
    assert '("request_events", "platform_events", "audit_events")' in source
    assert "BEFORE UPDATE OR DELETE ON {table}" in source
    assert "BEFORE TRUNCATE ON {table}" in source
    assert "sbe_reject_change" in source

    for path in sorted(VERSIONS.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        for privileges, objects in GRANT_ON_AUDIT.findall(text):
            granted = {part.strip().upper() for part in privileges.split(",")}
            assert granted <= {"SELECT", "INSERT"}, f"{path.name}: {privileges} on {objects}"
            assert "UPDATE" not in granted
            assert "DELETE" not in granted


def _audit_client(role: str) -> TestClient:
    """Real audit route. require_project reads project id then membership role from the script."""
    script: list[object] = [PROJECT_ID, role]
    if role in PERMISSIONS["read_audit"]:
        script.append([])  # list_audit SELECT after the permission check
    app = make_app(FakeConn(script=script))
    as_identity(app)
    return TestClient(app)


@pytest.mark.parametrize(
    ("role", "status"),
    [("viewer", 403), ("requester", 403), ("admin", 200), ("auditor", 200)],
)
def test_audit_read_is_403_for_viewer_and_requester_and_200_for_admin_and_auditor(role: str, status: int) -> None:
    """T-SI-11: GET /{slug}/audit is 403 for viewer and requester, 200 for admin and auditor."""
    assert PERMISSIONS["read_audit"] == frozenset({"auditor", "admin"})
    response = _audit_client(role).get(AUDIT_PATH)
    assert response.status_code == status, role
    if status == 200:
        assert response.json() == []
    else:
        assert response.json() == {"detail": "not allowed for your role"}
