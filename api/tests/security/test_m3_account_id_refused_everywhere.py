"""M3 (security): a 12-digit AWS account ID is refused in every string field of three inputs.

Inputs and fields covered:
- Create-request body: summary, configuration values (top level and nested, including a list of objects).
  Not covered: target_key (the server resolves it to a stored target, so a fake cannot model an unknown one; the
  target key itself is covered by the target create test) and resource_type (a fixed catalog allowlist).
- Target create: key, label (the target's name), aws_account_label, region_label, branch.
- Project create: slug, name, description.

How a refusal is proved without PostgreSQL: the database engine is replaced by a boundary fake. Every INSERT, UPDATE
or DELETE is recorded and stops the request with a 500 (the fake raises, and the app does not catch it). So:
- A refused input must answer 400 or 422, and no write may be recorded.
- A valid input must reach a write. The positive case stops the test from passing by refusing everything.

The fake answers the few reads the routes need (the target row, the AWS account row, no idempotency record). Route
permission checks are replaced by a fixed project context and a fixed platform-admin identity, so no membership query
runs. None of this needs PostgreSQL, so no test here is skipped. The full stored-row check against PostgreSQL is an
owner run and is not part of this file.

The account ID values are the AWS documentation example, not a real account.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy.sql.dml import Delete, Insert, Update

from app.auth.identity import Identity, current_identity
from app.auth.rbac import ProjectContext
from app.config import AppSettings
from app.main import create_app
from app.routers import requests_api
from app.settings import McpSettings

ACCOUNT_ID = "123456789012"  # AWS documentation example, not a real account
ACCOUNT_VALUE_KINDS: dict[str, str] = {
    "plain": ACCOUNT_ID,
    "embedded": f"prod account {ACCOUNT_ID} note",
}

PROJECT_SLUG = "m3-proj"
REQUESTS_PATH = f"/api/v1/projects/{PROJECT_SLUG}/requests"
TARGETS_PATH = f"/api/v1/projects/{PROJECT_SLUG}/targets"
REQUESTS_ROUTE = "/api/v1/projects/{slug}/requests"  # the route template, as FastAPI stores it
TARGETS_ROUTE = "/api/v1/projects/{slug}/targets"
PROJECTS_PATH = "/api/v1/projects"
REQUEST_HEADERS = {"Idempotency-Key": "m3-test-key-0001"}
REFUSED_STATUSES = (400, 422)

IDENTITY = Identity(user_id=uuid.UUID("00000000-0000-4000-8000-000000000001"), login="m3-admin", platform_admin=True)
PROJECT_CONTEXT = ProjectContext(
    project_id=uuid.UUID("00000000-0000-4000-8000-000000000002"),
    slug=PROJECT_SLUG,
    identity=IDENTITY,
    role="admin",
)
FIXED_ROW_ID = uuid.UUID("00000000-0000-4000-8000-000000000003")


@dataclass
class _FakeDatabase:
    """Records every write. A write stops the request, so a refused input can never leave a row behind."""

    writes: list[str] = field(default_factory=list)

    @property
    def engine(self) -> _FakeEngine:
        return _FakeEngine(self)


class _WriteReached(Exception):
    """Raised on a write. With raise_server_exceptions=False it becomes a 500, which a refused input must never see."""


class _Row:
    def __init__(self, row_id: uuid.UUID) -> None:
        self.id = row_id


class _FakeResult:
    def __init__(self, sql: str) -> None:
        self._sql = sql

    def first(self) -> _Row | None:
        # No idempotency record exists, so every create is a new request.
        return None if "idempotency_records" in self._sql else _Row(FIXED_ROW_ID)

    def scalar_one(self) -> uuid.UUID:
        return FIXED_ROW_ID

    def scalar_one_or_none(self) -> uuid.UUID:
        return FIXED_ROW_ID


class _FakeConnection:
    def __init__(self, database: _FakeDatabase) -> None:
        self._database = database

    def execute(self, statement: Any, *args: Any, **kwargs: Any) -> _FakeResult:
        if isinstance(statement, (Insert, Update, Delete)):
            self._database.writes.append(type(statement).__name__)
            raise _WriteReached("a write was reached")
        return _FakeResult(str(statement))

    @contextmanager
    def begin_nested(self) -> Iterator[None]:
        yield


class _FakeEngine:
    def __init__(self, database: _FakeDatabase) -> None:
        self._database = database

    @contextmanager
    def begin(self) -> Iterator[_FakeConnection]:
        yield _FakeConnection(self._database)

    @contextmanager
    def connect(self) -> Iterator[_FakeConnection]:
        yield _FakeConnection(self._database)


@dataclass
class _Harness:
    client: TestClient
    db: _FakeDatabase


def _override_project_context(app: FastAPI, path: str, method: str) -> None:
    """Replace the route's require_project dependency with the fixed project context (no membership query)."""
    for route in app.routes:
        if isinstance(route, APIRoute) and route.path == path and method in route.methods:
            for dependency in route.dependant.dependencies:
                if dependency.call.__qualname__.startswith("require_project.<locals>"):
                    app.dependency_overrides[dependency.call] = lambda: PROJECT_CONTEXT
                    return
    raise AssertionError(f"no require_project dependency on {method} {path}")


@pytest.fixture
def harness(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> _Harness:
    db = _FakeDatabase()
    mcp = McpSettings(
        token=None,
        projects=frozenset(),
        work_dir=tmp_path,
        source_repo=None,
        lease_ttl=timedelta(minutes=15),
        seed_demo=False,
    )
    settings = AppSettings(
        app_env="local",
        database_url=None,
        auth_mode="none",
        dev_user_login=IDENTITY.login,
        heartbeat_timeout=timedelta(seconds=120),
        sweep_interval=timedelta(seconds=15),
    )
    app = create_app(mcp, app_settings=settings, engine=db.engine)
    app.dependency_overrides[current_identity] = lambda: IDENTITY
    _override_project_context(app, REQUESTS_ROUTE, "POST")
    _override_project_context(app, TARGETS_ROUTE, "POST")
    # Target access is a separate permission check; it is not what this test is about.
    monkeypatch.setattr(requests_api, "target_allowed", lambda *args, **kwargs: True)
    return _Harness(client=TestClient(app, raise_server_exceptions=False), db=db)


# Create-request body. Each field is a function that builds the body with the value placed in that field.
VALID_REQUEST_CONFIGURATION: dict[str, Any] = {"label": "web-01"}


def _request_body(summary: str = "Add a web server", configuration: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "target_key": "uat-east",
        "operation": "create",
        "resource_type": "aws_instance",
        "summary": summary,
        "configuration": VALID_REQUEST_CONFIGURATION if configuration is None else configuration,
    }


REQUEST_FIELDS: dict[str, Callable[[str], dict[str, Any]]] = {
    "summary": lambda value: _request_body(summary=value),
    "configuration-value": lambda value: _request_body(configuration={"label": value}),
    "configuration-nested-object": lambda value: _request_body(configuration={"network": {"label": value}}),
    "configuration-nested-list": lambda value: _request_body(configuration={"zones": [value]}),
    "configuration-nested-list-object": lambda value: _request_body(configuration={"interfaces": [{"name": value}]}),
}
REQUEST_VALID: dict[str, Callable[[], dict[str, Any]]] = {
    "summary": lambda: _request_body(summary="Add a web server"),
    "configuration-value": lambda: _request_body(configuration={"label": "web-01"}),
    "configuration-nested-object": lambda: _request_body(configuration={"network": {"label": "app-subnet"}}),
    "configuration-nested-list": lambda: _request_body(configuration={"zones": ["zone-a"]}),
    "configuration-nested-list-object": lambda: _request_body(configuration={"interfaces": [{"name": "eth-main"}]}),
}

# Target create body. `label` is the target's name field; TargetIn has no separate name or description field.
TARGET_VALID: dict[str, Any] = {
    "key": "uat-east",
    "label": "UAT East",
    "aws_account_label": "Main account",
    "environment": "uat",
    "region_label": "eu-west-2",
    "branch": "main",
}
TARGET_FIELDS: tuple[str, ...] = ("key", "label", "aws_account_label", "region_label", "branch")

# Project create body. `slug` is included: it is a string field of this input and accepts a 12-digit value.
PROJECT_VALID: dict[str, Any] = {"slug": "m3-payments", "name": "Payments", "description": "Dev project"}
PROJECT_FIELDS: tuple[str, ...] = ("slug", "name", "description")


def _cases(fields: list[str] | tuple[str, ...]) -> list[Any]:
    return [pytest.param(field, kind, id=f"{field}-{kind}") for field in fields for kind in ACCOUNT_VALUE_KINDS]


def _assert_refused(harness: _Harness, response: Any) -> None:
    assert response.status_code in REFUSED_STATUSES, (
        f"expected a refusal (400 or 422), got {response.status_code}; writes reached: {harness.db.writes}"
    )
    assert harness.db.writes == [], "a refused input must not reach a write"


def _assert_accepted(harness: _Harness, response: Any) -> None:
    assert response.status_code not in REFUSED_STATUSES, f"a valid value was refused: {response.status_code}"
    assert harness.db.writes, "a valid value must reach the write"


# Create-request body


@pytest.mark.parametrize(("field", "kind"), _cases(list(REQUEST_FIELDS)))
def test_request_create_refuses_account_id(harness: _Harness, field: str, kind: str) -> None:
    body = REQUEST_FIELDS[field](ACCOUNT_VALUE_KINDS[kind])
    response = harness.client.post(REQUESTS_PATH, json=body, headers=REQUEST_HEADERS)
    _assert_refused(harness, response)


@pytest.mark.parametrize("field", list(REQUEST_VALID))
def test_request_create_accepts_valid_value(harness: _Harness, field: str) -> None:
    response = harness.client.post(REQUESTS_PATH, json=REQUEST_VALID[field](), headers=REQUEST_HEADERS)
    _assert_accepted(harness, response)


# Target create


def _target_body(field: str, value: str) -> dict[str, Any]:
    body = dict(TARGET_VALID)
    body[field] = value
    return body


@pytest.mark.parametrize(("field", "kind"), _cases(TARGET_FIELDS))
def test_target_create_refuses_account_id(harness: _Harness, field: str, kind: str) -> None:
    response = harness.client.post(TARGETS_PATH, json=_target_body(field, ACCOUNT_VALUE_KINDS[kind]))
    _assert_refused(harness, response)


def test_target_create_accepts_valid_value(harness: _Harness) -> None:
    response = harness.client.post(TARGETS_PATH, json=dict(TARGET_VALID))
    _assert_accepted(harness, response)


# Project create


def _project_body(field: str, value: str) -> dict[str, Any]:
    body = dict(PROJECT_VALID)
    body[field] = value
    return body


@pytest.mark.parametrize(("field", "kind"), _cases(PROJECT_FIELDS))
def test_project_create_refuses_account_id(harness: _Harness, field: str, kind: str) -> None:
    response = harness.client.post(PROJECTS_PATH, json=_project_body(field, ACCOUNT_VALUE_KINDS[kind]))
    _assert_refused(harness, response)


def test_project_create_accepts_valid_value(harness: _Harness) -> None:
    response = harness.client.post(PROJECTS_PATH, json=dict(PROJECT_VALID))
    _assert_accepted(harness, response)
