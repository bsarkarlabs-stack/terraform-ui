"""K03 host checks: connection references and simulated tests, with no app.main import.

Runs on a host where app.main cannot be imported (the regex DLL is blocked). The service and the router are mounted on
a small test-only app. The database dependency is replaced by a scripted fake connection. No network: socket is
patched and any attempt fails the test.
"""

from __future__ import annotations

import socket
import uuid
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.auth.identity import Identity, current_identity
from app.routers import connections_api
from app.services import connections
from app.services.connections import ConnectionRefused

PROJECT = "client-alpha"
OTHER = "client-beta"
ACCOUNT_ID = "1234" + "5678" + "9012"  # a 12-digit AWS account ID, built from parts (not a real account)
ACCESS_KEY = "AK" + "IA" + "ABCDEFGHIJKLMNOP"  # built from parts; a synthetic canary, not a credential


@pytest.fixture
def _clean_state(monkeypatch: pytest.MonkeyPatch) -> Any:
    """Opt-in socket guard for service tests. TestClient needs sockets for its own event loop, so router tests
    do not use this fixture."""
    connections.reset_connections()
    attempts: list[str] = []

    def refused(name: str) -> Any:
        def inner(*args: Any, **kwargs: Any) -> None:
            attempts.append(name)
            raise AssertionError(f"outside call attempted via {name}")

        return inner

    monkeypatch.setattr(socket, "create_connection", refused("create_connection"))
    monkeypatch.setattr(socket, "getaddrinfo", refused("getaddrinfo"))
    monkeypatch.setattr(socket.socket, "connect", refused("connect"))
    yield attempts
    connections.reset_connections()


def test_each_connection_kind_is_stored_as_a_name(_clean_state: list[str]) -> None:
    for kind in ("git", "aws", "workflow", "mcp"):
        row = connections.save_reference(project=PROJECT, kind=kind, label=f"{kind}-main", reference=f"ref/{kind}")
        assert row == {"kind": kind, "label": f"{kind}-main", "reference": f"ref/{kind}"}
    assert {row["kind"] for row in connections.list_references(project=PROJECT)} == {"git", "aws", "workflow", "mcp"}


@pytest.mark.parametrize(
    "reference",
    [
        ACCESS_KEY,
        "arn:aws:iam::" + ACCOUNT_ID + ":role/deploy",
        "https://git.invalid.example/org/repo.git",
        "role-" + ACCOUNT_ID,
        "",
        "x" * 121,
    ],
    ids=["access-key", "arn", "url", "account-id", "empty", "too-long"],
)
def test_raw_credentials_and_unsafe_names_are_refused(reference: str, _clean_state: list[str]) -> None:
    with pytest.raises(ConnectionRefused):
        connections.save_reference(project=PROJECT, kind="aws", label="deploy", reference=reference)
    assert connections.list_references(project=PROJECT) == []


def test_unknown_kind_is_refused(_clean_state: list[str]) -> None:
    with pytest.raises(ConnectionRefused):
        connections.save_reference(project=PROJECT, kind="ftp", label="x", reference="ref")


def test_a_foreign_project_reference_is_refused_and_not_listed(_clean_state: list[str]) -> None:
    connections.save_reference(project=OTHER, kind="git", label="shared", reference="ref/beta")
    with pytest.raises(ConnectionRefused):
        connections.simulate_test(project=PROJECT, kind="git", label="shared")
    assert connections.list_references(project=PROJECT) == []


def test_simulated_test_is_unavailable_and_makes_no_outside_call(_clean_state: list[str]) -> None:
    connections.save_reference(project=PROJECT, kind="mcp", label="mcp-main", reference="ref/mcp")
    result = connections.simulate_test(project=PROJECT, kind="mcp", label="mcp-main")
    assert result.status == "unavailable"
    assert result.reason == "simulated connection test"
    assert _clean_state == []
    assert connections.outside_call_count() == 0


def test_retry_is_audited_and_still_makes_no_outside_call(_clean_state: list[str]) -> None:
    connections.save_reference(project=PROJECT, kind="workflow", label="wf", reference="ref/wf")
    connections.simulate_test(project=PROJECT, kind="workflow", label="wf")
    connections.simulate_test(project=PROJECT, kind="workflow", label="wf", retry=True)
    actions = [event["action"] for event in connections.audit_events() if event["project"] == PROJECT]
    assert actions == ["connection.test", "connection.retry"]
    assert _clean_state == []


def test_forget_project_removes_only_that_project_and_keeps_audit(_clean_state: list[str]) -> None:
    connections.save_reference(project=PROJECT, kind="git", label="g", reference="ref/a")
    connections.save_reference(project=OTHER, kind="git", label="g", reference="ref/b")
    connections.simulate_test(project=PROJECT, kind="git", label="g")
    assert connections.forget_project_connections(project=PROJECT) == 1
    assert connections.list_references(project=PROJECT) == []
    assert [row["reference"] for row in connections.list_references(project=OTHER)] == ["ref/b"]
    assert any(event["project"] == PROJECT for event in connections.audit_events())
    with pytest.raises(ConnectionRefused):
        connections.simulate_test(project=PROJECT, kind="git", label="g")


# Router checks on a test-only app. The database is a scripted fake connection.


class _Result:
    def __init__(self, value: Any) -> None:
        self.value = value

    def scalar_one_or_none(self) -> Any:
        return self.value

    def scalar_one(self) -> Any:
        return self.value

    def scalar(self) -> Any:
        return self.value

    def first(self) -> Any:
        return self.value

    def all(self) -> list[Any]:
        return []


class _FakeConn:
    def __init__(self, project_id: uuid.UUID | None, role: str | None) -> None:
        self.project_id = project_id
        self.role = role

    def execute(self, stmt: Any) -> _Result:
        text = str(stmt)
        if "project_memberships.role" in text:
            return _Result(self.role)
        if "projects.id" in text and "projects.slug" in text:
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


def _client(*, flags: frozenset[str], role: str | None, project_id: uuid.UUID | None = None) -> TestClient:
    app = FastAPI()
    app.state.app_settings = SimpleNamespace(features=flags, app_env="local")
    app.state.engine = _FakeEngine(_FakeConn(project_id or uuid.uuid4(), role))
    app.dependency_overrides[current_identity] = lambda: Identity(
        user_id=uuid.uuid4(), login="tester", platform_admin=False
    )
    app.include_router(connections_api.router)
    return TestClient(app, raise_server_exceptions=False)


FLAG = frozenset({"connection_tests"})


def test_flag_off_answers_404_on_every_connection_route() -> None:
    client = _client(flags=frozenset(), role="admin")
    assert client.get(f"/api/v1/projects/{PROJECT}/connection-refs").status_code == 404
    body = {"kind": "git", "label": "g", "reference": "ref/g"}
    assert client.post(f"/api/v1/projects/{PROJECT}/connection-refs", json=body).status_code == 404
    assert client.post(f"/api/v1/projects/{PROJECT}/connection-refs/test", json=body).status_code == 404


def test_member_without_manage_permission_cannot_save_or_test() -> None:
    client = _client(flags=FLAG, role="requester")
    body = {"kind": "git", "label": "g", "reference": "ref/g"}
    assert client.post(f"/api/v1/projects/{PROJECT}/connection-refs", json=body).status_code == 403
    assert client.post(f"/api/v1/projects/{PROJECT}/connection-refs/test", json=body).status_code == 403


def test_admin_saves_tests_and_retries_through_the_router() -> None:
    client = _client(flags=FLAG, role="admin")
    body = {"kind": "aws", "label": "deploy", "reference": "ref/aws-deploy"}
    saved = client.post(f"/api/v1/projects/{PROJECT}/connection-refs", json=body)
    assert saved.status_code == 201
    assert saved.json() == body
    tested = client.post(f"/api/v1/projects/{PROJECT}/connection-refs/test", json={"kind": "aws", "label": "deploy"})
    assert tested.status_code == 200
    assert tested.json()["status"] == "unavailable"
    retried = client.post(f"/api/v1/projects/{PROJECT}/connection-refs/retry", json={"kind": "aws", "label": "deploy"})
    assert retried.status_code == 200
    assert retried.json()["status"] == "unavailable"


def test_raw_credential_on_save_is_a_400_with_a_fixed_reason() -> None:
    client = _client(flags=FLAG, role="admin")
    body = {"kind": "git", "label": "g", "reference": ACCESS_KEY}
    response = client.post(f"/api/v1/projects/{PROJECT}/connection-refs", json=body)
    assert response.status_code == 400
    assert response.json()["detail"] == "invalid connection reference"
    assert ACCESS_KEY not in response.text


def test_test_of_a_reference_not_in_the_project_is_a_404() -> None:
    client = _client(flags=FLAG, role="admin")
    response = client.post(f"/api/v1/projects/{PROJECT}/connection-refs/test", json={"kind": "git", "label": "missing"})
    assert response.status_code == 404
