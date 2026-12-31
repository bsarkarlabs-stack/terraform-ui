"""K03 connection references and simulated tests. Host only. No outside call."""

from __future__ import annotations

import socket
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.auth.identity import Identity, current_identity
from app.auth.rbac import ProjectContext
from app.config import AppSettings
from app.main import create_app
from app.services.connections import (
    ConnectionRefused,
    audit_events,
    reset_connections,
    save_reference,
    simulate_test,
)
from app.store.requests import InMemoryRequestStore

ADMIN = Identity(uuid.UUID(int=1), "test-admin", True)
PROJECT_ID = uuid.UUID(int=9)


@pytest.fixture(autouse=True)
def _reset() -> Iterator[None]:
    reset_connections()
    yield
    reset_connections()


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
    def __init__(self, values: list[Any] | None) -> None:
        self._values = None if values is None else list(values)

    def execute(self, statement: Any, *args: Any, **kwargs: Any) -> _FakeResult:
        del statement, args, kwargs
        if self._values is None:
            return _FakeResult(PROJECT_ID)
        if not self._values:
            return _FakeResult(None)
        return _FakeResult(self._values.pop(0))


class _SeqEngine:
    def __init__(self, values: list[Any] | None = None) -> None:
        self._values = values

    @contextmanager
    def begin(self) -> Iterator[_SeqConn]:
        yield _SeqConn(self._values)


def _client(*enabled: str, role: str | None = "admin", engine_values: list[Any] | None = None) -> TestClient:
    app = create_app(
        store=InMemoryRequestStore(),
        app_settings=_settings(*enabled),
        engine=_SeqEngine(engine_values),  # type: ignore[arg-type]
    )
    app.dependency_overrides[current_identity] = lambda: ADMIN
    if role is not None:
        ctx = ProjectContext(project_id=PROJECT_ID, slug="demo", identity=ADMIN, role=role)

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


def test_flag_off_hides_connection_routes() -> None:
    client = _client()
    assert client.get("/api/v1/projects/demo/connection-refs").status_code == 404
    assert client.post(
        "/api/v1/projects/demo/connection-refs",
        json={"kind": "git", "label": "repo", "reference": "platform-repo"},
    ).status_code == 404
    assert client.post(
        "/api/v1/projects/demo/connection-refs/test",
        json={"kind": "git", "label": "repo"},
    ).status_code == 404
    assert client.post(
        "/api/v1/projects/demo/connection-refs/retry",
        json={"kind": "git", "label": "repo"},
    ).status_code == 404


def test_references_store_a_name_and_refuse_raw_credentials() -> None:
    for kind in ("git", "aws", "workflow", "mcp"):
        saved = save_reference(project="demo", kind=kind, label=f"{kind}-label", reference=f"{kind}-ref")
        assert saved == {"kind": kind, "label": f"{kind}-label", "reference": f"{kind}-ref"}
    with pytest.raises(ConnectionRefused):
        save_reference(project="demo", kind="aws", label="bad", reference="AKIA" + "A" * 16)
    with pytest.raises(ConnectionRefused):
        save_reference(project="demo", kind="mcp", label="token", reference="ghp_" + "b" * 24)
    with pytest.raises(ConnectionRefused):
        save_reference(project="demo", kind="aws", label="acct", reference="123456789012")
    with pytest.raises(ConnectionRefused):
        save_reference(project="demo", kind="aws", label="role", reference="arn:aws:iam::role/demo")
    with pytest.raises(ConnectionRefused):
        save_reference(project="demo", kind="git", label="url", reference="https://example.invalid/repo")


def test_a_reference_of_another_project_is_refused() -> None:
    save_reference(project="other", kind="workflow", label="deploy", reference="workflow-ref")
    with pytest.raises(ConnectionRefused, match="another project"):
        simulate_test(project="demo", kind="workflow", label="deploy")


def _outside_attempts(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """A real counter: every socket-level attempt is appended to the returned list and then refused.

    Patched at the socket layer, so a code path that would reach the network is counted even if it fails.
    """
    attempts: list[str] = []

    def counted(name: str) -> Any:
        def refuse(*_args: Any, **_kwargs: Any) -> None:
            attempts.append(name)
            raise AssertionError(f"outside call attempted via {name}")

        return refuse

    monkeypatch.setattr(socket, "create_connection", counted("create_connection"))
    monkeypatch.setattr(socket, "getaddrinfo", counted("getaddrinfo"))
    monkeypatch.setattr(socket.socket, "connect", counted("connect"))
    return attempts


def test_simulated_test_is_unavailable_and_makes_zero_outside_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    attempts = _outside_attempts(monkeypatch)
    save_reference(project="demo", kind="mcp", label="agent", reference="mcp-ref")
    result = simulate_test(project="demo", kind="mcp", label="agent")
    assert result.status == "unavailable"
    assert result.reason == "simulated connection test"
    assert attempts == []
    retried = simulate_test(project="demo", kind="mcp", label="agent", retry=True)
    assert retried.status == "unavailable"
    assert any(event["action"] == "connection.retry" for event in audit_events())
    assert attempts == []


def test_flag_on_lists_saved_reference(monkeypatch: pytest.MonkeyPatch) -> None:
    attempts = _outside_attempts(monkeypatch)
    client = _client("connection_tests")
    created = client.post(
        "/api/v1/projects/demo/connection-refs",
        json={"kind": "git", "label": "repo", "reference": "platform-repo"},
    )
    assert created.status_code == 201, created.text
    listed = client.get("/api/v1/projects/demo/connection-refs")
    assert listed.status_code == 200
    assert listed.json() == [{"kind": "git", "label": "repo", "reference": "platform-repo"}]
    tested = client.post("/api/v1/projects/demo/connection-refs/test", json={"kind": "git", "label": "repo"})
    assert tested.status_code == 200
    assert tested.json()["status"] == "unavailable"
    retried = client.post("/api/v1/projects/demo/connection-refs/retry", json={"kind": "git", "label": "repo"})
    assert retried.status_code == 200
    assert retried.json()["status"] == "unavailable"
    assert any(event["action"] == "connection.retry" for event in audit_events())
    assert attempts == []


def test_member_cannot_save_or_test_a_connection() -> None:
    client = _client("connection_tests", role=None, engine_values=[PROJECT_ID, "developer", None])
    created = client.post(
        "/api/v1/projects/demo/connection-refs",
        json={"kind": "git", "label": "repo", "reference": "platform-repo"},
    )
    assert created.status_code == 403
    tested = client.post("/api/v1/projects/demo/connection-refs/test", json={"kind": "git", "label": "repo"})
    assert tested.status_code == 403


def test_unknown_project_hides_connection_routes() -> None:
    client = _client("connection_tests", role=None, engine_values=[None])
    listed = client.get("/api/v1/projects/other-project/connection-refs")
    assert listed.status_code == 404
