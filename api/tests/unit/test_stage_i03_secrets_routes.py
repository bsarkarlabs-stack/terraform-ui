"""I03-A route, redaction and rotation checks. Host TestClient; the Lead mounts the router in the running app.

The router is included on the test app because `extensions.py` is edited only by the Lead.
"""

from __future__ import annotations

import inspect
import secrets
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.auth.identity import Identity, current_identity
from app.auth.rbac import ProjectContext
from app.auth.token_rotation import (
    issue_agent_session,
    reset_rotation_state,
    rotate_mcp_token,
    verify_agent_session,
    verify_mcp_token,
)
from app.config import AppSettings
from app.main import create_app
from app.routers.secrets_api import router as secrets_router
from app.secrets.reference import reset_references
from app.security.redaction import looks_like_secret
from app.store.requests import InMemoryRequestStore

WRITE_PATH = "/api/v1/projects/demo/secrets"
ROTATE_PATH = "/api/v1/platform/mcp-token/rotate"
ADMIN = Identity(uuid.UUID(int=1), "test-admin", True)
MEMBER = Identity(uuid.UUID(int=2), "test-member", False)
PROJECT_ID = uuid.UUID(int=9)


@pytest.fixture(autouse=True)
def _reset_secret_state() -> Iterator[None]:
    reset_references()
    reset_rotation_state()
    yield
    reset_references()
    reset_rotation_state()


def _settings(*enabled: str) -> AppSettings:
    base = AppSettings(
        app_env="test",
        database_url=None,
        auth_mode="none",
        dev_user_login="local-owner",
        heartbeat_timeout=timedelta(seconds=120),
        sweep_interval=timedelta(seconds=15),
        store="memory",
    )
    return replace(base, features=frozenset(enabled))


class _FakeResult:
    def __init__(self, value: Any) -> None:
        self._value = value

    def scalar_one_or_none(self) -> Any:
        return self._value

    def first(self) -> Any:
        return self._value


class _SeqConn:
    def __init__(self, values: list[Any]) -> None:
        self._values = list(values)

    def execute(self, statement: Any, *args: Any, **kwargs: Any) -> _FakeResult:
        del statement, args, kwargs
        if not self._values:
            return _FakeResult(None)
        return _FakeResult(self._values.pop(0))


class _SeqEngine:
    def __init__(self, values: list[Any]) -> None:
        self._values = values

    @contextmanager
    def begin(self) -> Iterator[_SeqConn]:
        yield _SeqConn(self._values)


def _client(
    *enabled: str,
    identity: Identity | None = ADMIN,
    role: str | None = "admin",
    engine_values: list[Any] | None = None,
) -> TestClient:
    engine = _SeqEngine(engine_values) if engine_values is not None else _SeqEngine([PROJECT_ID, "admin"])
    app = create_app(store=InMemoryRequestStore(), app_settings=_settings(*enabled), engine=engine)  # type: ignore[arg-type]
    app.include_router(secrets_router)
    if identity is not None:
        app.dependency_overrides[current_identity] = lambda: identity
    if role is not None:
        ctx = ProjectContext(project_id=PROJECT_ID, slug="demo", identity=identity or ADMIN, role=role)

        def _ctx() -> ProjectContext:
            return ctx

        for route in app.routes:
            stack = [getattr(route, "dependant", None)]
            while stack:
                current = stack.pop()
                if current is None:
                    continue
                for sub in current.dependencies:
                    qualname = getattr(sub.call, "__qualname__", "")
                    if qualname.startswith("require_project.<locals>.dependency"):
                        app.dependency_overrides[sub.call] = _ctx
                    stack.append(sub)
    return TestClient(app)


def test_secret_input_route_answers_404_when_the_flag_is_off() -> None:
    client = _client()
    response = client.post(WRITE_PATH, json={"reference": "db", "value": "contract-" + secrets.token_urlsafe(8)})
    assert response.status_code == 404
    listed = client.get(WRITE_PATH)
    assert listed.status_code == 404


def test_write_only_route_returns_fingerprint_and_never_the_value() -> None:
    client = _client("secret_input")
    value = "contract-" + secrets.token_urlsafe(12)
    response = client.post(WRITE_PATH, json={"reference": "db-password", "value": value})
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"fingerprint"}
    assert value not in response.text
    listed = client.get(WRITE_PATH)
    assert listed.status_code == 200
    assert value not in listed.text
    assert listed.json()[0]["fingerprint"] == body["fingerprint"]


def test_write_only_route_refuses_a_body_over_64_kb() -> None:
    client = _client("secret_input")
    response = client.post(WRITE_PATH, json={"reference": "db", "value": "x" * (64 * 1024 + 1)})
    assert response.status_code == 413
    assert "x" * 32 not in response.text


def test_write_route_is_403_for_the_wrong_role() -> None:
    client = _client("secret_input", identity=MEMBER, role=None, engine_values=[PROJECT_ID, "viewer", None])
    response = client.post(WRITE_PATH, json={"reference": "db", "value": "contract-" + secrets.token_urlsafe(8)})
    assert response.status_code == 403


def test_secret_references_are_not_visible_in_another_project() -> None:
    client = _client("secret_input")
    value = "contract-" + secrets.token_urlsafe(12)
    written = client.post(WRITE_PATH, json={"reference": "db-password", "value": value})
    assert written.status_code == 200
    other = client.get("/api/v1/projects/other-project/secrets")
    assert other.status_code == 200
    assert other.json() == []
    assert value not in other.text
    listed = client.get(WRITE_PATH)
    assert listed.json()[0]["name"] == "db-password"


def test_write_route_is_404_for_the_wrong_project() -> None:
    client = _client("secret_input", role=None, engine_values=[None])
    response = client.post(
        "/api/v1/projects/other-project/secrets",
        json={"reference": "db", "value": "contract-" + secrets.token_urlsafe(8)},
    )
    assert response.status_code == 404


def test_token_rotation_route_answers_404_when_the_flag_is_off() -> None:
    client = _client()
    response = client.post(ROTATE_PATH, json={"current": secrets.token_urlsafe(16)})
    assert response.status_code == 404


def test_token_rotation_route_refuses_a_non_admin() -> None:
    client = _client("token_rotation", identity=MEMBER, role="admin")
    response = client.post(ROTATE_PATH, json={"current": secrets.token_urlsafe(16)})
    assert response.status_code == 403


def test_old_agent_session_is_refused_after_rotation() -> None:
    old = secrets.token_urlsafe(32)
    session = issue_agent_session()
    rotation = rotate_mcp_token(current=old)
    assert verify_mcp_token(old) is False
    assert verify_agent_session(session) is False
    fresh = issue_agent_session()
    assert verify_agent_session(fresh) is True
    assert rotation.old_agent_sessions_refused is True


def test_rotation_module_does_not_import_mcp_server() -> None:
    import app.auth.token_rotation as module

    source = inspect.getsource(module)
    assert "import mcp_server" not in source
    assert "from app.mcp_server" not in source
    assert "from app import mcp_server" not in source


def test_real_looking_secrets_are_blocked_and_benign_counts_stay_valid() -> None:
    fake_key = "AKIA" + "0" * 16
    assert looks_like_secret(fake_key) is True
    assert looks_like_secret("password = FAKE_PASSWORD_1") is True
    assert looks_like_secret("tokenizer: cl100k_base") is False
    assert looks_like_secret("token_count: 12") is False
    assert looks_like_secret("lifetime: 3600") is False
    assert looks_like_secret("session_lifetime: 12") is False


def test_scan_finds_a_real_looking_secret_in_an_event_file(tmp_path: Path) -> None:
    from app.security.secret_scan import scan

    events = tmp_path / "events"
    events.mkdir()
    (events / "export.json").write_text('{"note": "AKIA' + "0" * 16 + '"}\n', encoding="utf-8")
    (events / "ok.json").write_text('{"token_count": 12, "lifetime": 3600}\n', encoding="utf-8")
    assert len(scan(paths=[events], sentinels=[]).hits) == 1


def test_aws_provider_refuses_a_missing_client() -> None:
    from app.secrets.aws_secrets_manager import AwsSecretsManagerProvider

    with pytest.raises(ValueError, match="stub client"):
        AwsSecretsManagerProvider(client=None)
