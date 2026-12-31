"""J02 host checks: second-client provisioning, client offboarding, and the local fake sign-in key.

Runs on a host where app.main cannot be imported. Routes are mounted on a test-only app with the identity replaced by
an override and the database replaced by a scripted fake connection. No network, no real identity provider.

Not covered here (needs PostgreSQL in Docker, not run on the host): the archived-project 404 on the next request
(app/auth/rbac.py checks status "active"), the transaction rollback on failure, and the audit rows in the database.
"""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.auth.identity import Identity, current_identity
from app.auth.oidc_fake import issue_test_token
from app.routers import client_lifecycle_api, identity_fake_api
from app.secrets.reference import ReferenceRevokedError, reset_references, resolve_reference, store_reference
from app.services import connections

ALPHA = "client-alpha"
BETA = "client-beta"
ADMIN_LOGIN = "second-owner"
LOCAL_KEY = "j02-local-only-signing-key-0123456789abcdef"  # test value, not a credential


class _Result:
    def __init__(self, value: Any) -> None:
        self.value = value

    def scalar_one_or_none(self) -> Any:
        return self.value

    def scalar_one(self) -> Any:
        return self.value

    def first(self) -> Any:
        return self.value

    def all(self) -> list[Any]:
        return [] if self.value is None else [self.value]


class _FakeConn:
    def __init__(self, project_id: uuid.UUID | None, role: str | None, user_id: uuid.UUID | None) -> None:
        self.project_id = project_id
        self.role = role
        self.user_id = user_id
        self.statements: list[str] = []

    def execute(self, stmt: Any) -> _Result:
        text = str(stmt)
        self.statements.append(text)
        if "RETURNING" in text:
            return _Result(uuid.uuid4())
        if "project_memberships.role" in text:
            return _Result(self.role)
        if "users.id" in text and "users.login" in text:
            return _Result(self.user_id)
        if "projects.id" in text and "projects.slug" in text:
            return _Result(self.project_id)
        if "projects.id" in text:
            return _Result(self.project_id)
        return _Result(None)


class _FakeEngine:
    def __init__(self, conn: _FakeConn) -> None:
        self.conn = conn

    def begin(self) -> Any:
        conn = self.conn

        class _Ctx:
            def __enter__(self) -> _FakeConn:
                return conn

            def __exit__(self, *exc: object) -> bool:
                return False

        return _Ctx()

    connect = begin


@pytest.fixture(autouse=True)
def _clean_stores() -> Any:
    reset_references()
    connections.reset_connections()
    yield
    reset_references()
    connections.reset_connections()


def _identity(*, platform_admin: bool) -> Identity:
    return Identity(user_id=uuid.uuid4(), login="platform-user", platform_admin=platform_admin)


def _client(
    *,
    flags: frozenset[str],
    platform_admin: bool,
    role: str | None = "admin",
    project_id: uuid.UUID | None = None,
    user_id: uuid.UUID | None = None,
) -> tuple[TestClient, _FakeConn]:
    conn = _FakeConn(project_id or uuid.uuid4(), role, user_id)
    app = FastAPI()
    app.state.app_settings = SimpleNamespace(features=flags, app_env="local")
    app.state.engine = _FakeEngine(conn)
    identity = _identity(platform_admin=platform_admin)
    app.dependency_overrides[current_identity] = lambda: identity
    app.include_router(client_lifecycle_api.router)
    return TestClient(app, raise_server_exceptions=False), conn


FLAG = frozenset({"client_lifecycle"})


def test_flag_off_answers_404_on_both_lifecycle_routes() -> None:
    client, _ = _client(flags=frozenset(), platform_admin=True)
    body = {"slug": "client-gamma", "name": "Gamma", "admin_login": ADMIN_LOGIN}
    assert client.post("/api/v1/client-lifecycle/clients", json=body).status_code == 404
    assert client.post(f"/api/v1/projects/{ALPHA}/offboarding", json={"confirm_slug": ALPHA}).status_code == 404


def test_provisioning_needs_a_platform_admin() -> None:
    client, conn = _client(flags=FLAG, platform_admin=False)
    body = {"slug": "client-gamma", "name": "Gamma", "admin_login": ADMIN_LOGIN}
    response = client.post("/api/v1/client-lifecycle/clients", json=body)
    assert response.status_code == 403
    assert any("access.denied" in text or "audit_events" in text for text in conn.statements)
    assert not any("INTO projects" in text for text in conn.statements)


def test_provisioning_refuses_an_unknown_admin_login() -> None:
    client, conn = _client(flags=FLAG, platform_admin=True, user_id=None)
    body = {"slug": "client-gamma", "name": "Gamma", "admin_login": "nobody"}
    response = client.post("/api/v1/client-lifecycle/clients", json=body)
    assert response.status_code == 400
    assert not any("INTO projects" in text for text in conn.statements)


def test_provisioning_creates_one_admin_project_and_refuses_secret_or_account_names() -> None:
    client, conn = _client(flags=FLAG, platform_admin=True, user_id=uuid.uuid4())
    ok = client.post(
        "/api/v1/client-lifecycle/clients",
        json={"slug": "client-gamma", "name": "Gamma client", "admin_login": ADMIN_LOGIN},
    )
    assert ok.status_code == 201
    assert ok.json() == {"slug": "client-gamma", "name": "Gamma client", "status": "active"}
    assert any("INTO projects" in text for text in conn.statements)
    assert any("INTO project_memberships" in text for text in conn.statements)

    secret_name = "Gamma " + "AK" + "IA" + "ABCDEFGHIJKLMNOP"  # synthetic canary built from parts
    refused = client.post(
        "/api/v1/client-lifecycle/clients",
        json={"slug": "client-delta", "name": secret_name, "admin_login": ADMIN_LOGIN},
    )
    assert refused.status_code == 400
    assert "AK" + "IA" not in refused.text


def test_offboarding_needs_a_platform_admin_even_for_a_project_admin() -> None:
    client, conn = _client(flags=FLAG, platform_admin=False, role="admin")
    response = client.post(f"/api/v1/projects/{ALPHA}/offboarding", json={"confirm_slug": ALPHA})
    assert response.status_code == 403
    assert not any("SET status" in text or "status=" in text for text in conn.statements)


def test_offboarding_refuses_a_wrong_confirmation_and_changes_nothing() -> None:
    store_reference("alpha-token", "fp-alpha", project=ALPHA)
    connections.save_reference(project=ALPHA, kind="git", label="g", reference="ref/alpha")
    client, conn = _client(flags=FLAG, platform_admin=True, role="admin")
    response = client.post(f"/api/v1/projects/{ALPHA}/offboarding", json={"confirm_slug": BETA})
    assert response.status_code == 400
    assert not any(text.startswith("UPDATE projects") for text in conn.statements)
    assert resolve_reference("alpha-token", project=ALPHA).revoked is False
    assert len(connections.list_references(project=ALPHA)) == 1


def test_offboarding_archives_revokes_references_and_keeps_other_clients() -> None:
    store_reference("alpha-token", "fp-alpha", project=ALPHA)
    store_reference("beta-token", "fp-beta", project=BETA)
    connections.save_reference(project=ALPHA, kind="git", label="g", reference="ref/alpha")
    connections.save_reference(project=BETA, kind="git", label="g", reference="ref/beta")
    client, conn = _client(flags=FLAG, platform_admin=True, role="admin")

    response = client.post(f"/api/v1/projects/{ALPHA}/offboarding", json={"confirm_slug": ALPHA})

    assert response.status_code == 200
    assert response.json() == {
        "slug": ALPHA,
        "status": "archived",
        "secret_references_revoked": 1,
        "connection_references_removed": 1,
    }
    assert any(text.startswith("UPDATE projects") and "status" in text for text in conn.statements)
    with pytest.raises(ReferenceRevokedError):
        resolve_reference("alpha-token", project=ALPHA)
    assert resolve_reference("beta-token", project=BETA).revoked is False
    assert connections.list_references(project=ALPHA) == []
    assert [row["reference"] for row in connections.list_references(project=BETA)] == ["ref/beta"]


# Local fake sign-in key (identity_fake_api). The key comes from the environment of a local or test run only.


def _whoami_client(*, app_env: str, monkeypatch: pytest.MonkeyPatch, key: str | None) -> TestClient:
    if key is None:
        monkeypatch.delenv(identity_fake_api.LOCAL_KEY_ENV, raising=False)
    else:
        monkeypatch.setenv(identity_fake_api.LOCAL_KEY_ENV, key)
    app = FastAPI()
    app.state.app_settings = SimpleNamespace(features=frozenset({"oidc_sign_in"}), app_env=app_env)
    app.include_router(identity_fake_api.router)
    return TestClient(app, raise_server_exceptions=False)


def _signed(key: str) -> str:
    return issue_test_token(
        subject="local-user",
        expires_at=4_102_444_800,
        key=key.encode("utf-8"),
        groups=("sbe-platform-admins",),
    )


def test_local_run_with_a_key_accepts_a_token_signed_with_it(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _whoami_client(app_env="local", monkeypatch=monkeypatch, key=LOCAL_KEY)
    response = client.get("/api/v1/identity-fake/whoami", headers={"authorization": f"Bearer {_signed(LOCAL_KEY)}"})
    assert response.status_code == 200
    assert response.json() == {"subject": "local-user", "role": "admin"}


def test_local_run_without_a_key_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _whoami_client(app_env="local", monkeypatch=monkeypatch, key=None)
    response = client.get("/api/v1/identity-fake/whoami", headers={"authorization": f"Bearer {_signed(LOCAL_KEY)}"})
    assert response.status_code == 503


def test_a_short_key_is_not_used(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _whoami_client(app_env="local", monkeypatch=monkeypatch, key="too-short")
    response = client.get("/api/v1/identity-fake/whoami", headers={"authorization": f"Bearer {_signed('too-short')}"})
    assert response.status_code == 503


def test_production_never_uses_the_local_key(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _whoami_client(app_env="production", monkeypatch=monkeypatch, key=LOCAL_KEY)
    response = client.get("/api/v1/identity-fake/whoami", headers={"authorization": f"Bearer {_signed(LOCAL_KEY)}"})
    assert response.status_code == 503
