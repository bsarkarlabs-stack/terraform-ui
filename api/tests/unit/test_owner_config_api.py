"""Unit tests for the read-only owner-config route (dev-14). No database, no network.

The route is platform-admin only and returns the owner facts with their status. Fixtures are placeholders or fake
overrides only.
"""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from app.auth.identity import Identity, current_identity
from app.config import AppSettings
from app.main import create_app
from app.store.requests import InMemoryRequestStore

OWNER_ENV_NAMES = (
    "SBE_OWNER_IDP_NAME",
    "SBE_OWNER_TEAM",
    "SBE_OWNER_GITHUB_LOGINS",
    "SBE_OWNER_MEMBERSHIP",
    "SBE_OWNER_APPROVERS",
    "SBE_OWNER_AUTOMATION_REPO",
)


def _admin() -> Identity:
    return Identity(user_id=uuid.UUID(int=7), login="test-admin", platform_admin=True)


def _member() -> Identity:
    return Identity(user_id=uuid.UUID(int=8), login="test-member", platform_admin=False)


def _client(identity: Identity | None, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    # The autouse conftest sets APP_ENV=test and SBE_STORE=memory. Owner config is loaded the normal way.
    for name in OWNER_ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
    app = create_app(store=InMemoryRequestStore(), app_settings=AppSettings.from_env())
    if identity is not None:
        app.dependency_overrides[current_identity] = lambda: identity
    return TestClient(app)


def test_OWNER_API_1_admin_gets_the_placeholders_with_status(monkeypatch: pytest.MonkeyPatch) -> None:
    response = _client(_admin(), monkeypatch).get("/api/v1/owner-config")
    assert response.status_code == 200
    body = response.json()
    assert body["idp_name"] == {"value": "placeholder-idp", "status": "PLACEHOLDER-OWNER-REVIEW"}
    assert body["team"] == {"value": "placeholder-team", "status": "PLACEHOLDER-OWNER-REVIEW"}
    assert body["automation_repo"] == {
        "value": "placeholder-automation-repo",
        "status": "PLACEHOLDER-OWNER-REVIEW",
    }
    assert [item["value"] for item in body["github_logins"]] == [
        "github-user-placeholder-1",
        "github-user-placeholder-2",
    ]
    assert [item["value"] for item in body["approvers"]] == ["approver-placeholder-1", "approver-placeholder-2"]
    assert all(item["status"] == "PLACEHOLDER-OWNER-REVIEW" for item in body["approvers"])
    assert [(line["github_login"]["value"], line["role"]["value"]) for line in body["membership"]] == [
        ("github-user-placeholder-1", "requester"),
        ("github-user-placeholder-2", "approver"),
    ]


def test_OWNER_API_2_env_override_is_returned_with_owner_supplied_status(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SBE_OWNER_TEAM", "test-team-override")
    monkeypatch.setenv("SBE_OWNER_GITHUB_LOGINS", "test-login-a,test-login-b")
    monkeypatch.setenv("SBE_OWNER_MEMBERSHIP", "test-login-a:viewer,test-login-b:admin")
    app = create_app(store=InMemoryRequestStore(), app_settings=AppSettings.from_env())
    app.dependency_overrides[current_identity] = _admin
    body = TestClient(app).get("/api/v1/owner-config").json()
    assert body["team"] == {"value": "test-team-override", "status": "OWNER-SUPPLIED"}
    assert body["idp_name"]["status"] == "PLACEHOLDER-OWNER-REVIEW"


def test_OWNER_API_3_response_carries_no_secret_shaped_key(monkeypatch: pytest.MonkeyPatch) -> None:
    body = _client(_admin(), monkeypatch).get("/api/v1/owner-config").json()
    rendered = repr(body).lower()
    for forbidden in ("secret", "token", "password", "arn:", "database_url"):
        assert forbidden not in rendered


def test_OWNER_API_4_unauthenticated_request_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    # No identity override: the default auth mode (none) answers 401 on project-free calls.
    response = _client(None, monkeypatch).get("/api/v1/owner-config")
    assert response.status_code == 401


def test_OWNER_API_5_non_admin_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    response = _client(_member(), monkeypatch).get("/api/v1/owner-config")
    assert response.status_code == 403


def test_OWNER_API_6_the_route_is_read_only(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _client(_admin(), monkeypatch)
    assert client.post("/api/v1/owner-config", json={}).status_code == 405
    assert client.put("/api/v1/owner-config", json={}).status_code == 405
    assert client.delete("/api/v1/owner-config").status_code == 405
