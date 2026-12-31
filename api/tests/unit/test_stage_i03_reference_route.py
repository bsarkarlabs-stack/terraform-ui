"""Stage I03: the write route refuses a secret pasted into the reference name, with a fixed message.

Imports app.routers.secrets_api, which pulls in the inventory chain (hcl2, regex). On a host where the regex
extension is blocked this file is a collection error, not a pass. The host-runnable part is in
test_stage_i03_zoya_fixes.py. The feature flag and require_project are bypassed here by calling the route
function directly; the flag and role wiring are covered by the existing I03 route tests.
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from fastapi import HTTPException

from app.auth.identity import Identity
from app.auth.rbac import ProjectContext
from app.routers import secrets_api
from app.secrets import reference as reference_store

FAKE_AKIA = "AKIA" + "0" * 16  # test-only, matches the AKIA rule shape


@pytest.fixture(autouse=True)
def _clean_references() -> Any:
    reference_store.reset_references()
    yield
    reference_store.reset_references()


def _admin_context() -> ProjectContext:
    identity = Identity(uuid.UUID(int=7), "admin-one", False)
    return ProjectContext(project_id=uuid.uuid4(), slug="demo", identity=identity, role="admin")


def test_route_refuses_a_secret_in_the_reference_name_with_a_fixed_message() -> None:
    body = secrets_api.SecretWriteIn(reference=FAKE_AKIA, value="benign-value")
    with pytest.raises(HTTPException) as refusal:
        secrets_api.write_project_secret("demo", body, _admin_context())
    assert refusal.value.status_code == 400
    assert refusal.value.detail == "invalid reference name"
    assert FAKE_AKIA not in str(refusal.value.detail)
    assert reference_store.list_references(project="demo") == ()


def test_route_accepts_an_ordinary_reference_and_returns_only_a_fingerprint() -> None:
    body = secrets_api.SecretWriteIn(reference="mcp-ref", value="benign-value")
    receipt = secrets_api.write_project_secret("demo", body, _admin_context())
    assert set(receipt) == {"fingerprint"}
