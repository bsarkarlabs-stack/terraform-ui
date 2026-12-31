"""Stage K, K-2 (stack list GET): the route must build its schema and serialize rows, with no database.

GET /api/v1/projects/{slug}/stacks returned HTTP 500 on sbe-e2e: the return annotation `list[StackOut]` named a class
that projects_api.py imported only inside the function (a circular import), so FastAPI could not resolve the response
model. The same unresolved reference broke /openapi.json. StackOut now lives in projects_api.py next to ProjectOut and
TargetOut, so the route keeps `list[StackOut]` and the OpenAPI document keeps the typed field names.

The auth dependency and the database access are replaced. Everything else (routing, response model, serialization) is
the real code path.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import projects_api
from tests.unit.test_stage_k_support import project_context

PATH = "/api/v1/projects/stage-k-unit/stacks"
PATH_TEMPLATE = "/api/v1/projects/{slug}/stacks"


class _Rows:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def all(self) -> list[Any]:
        return self._rows


class _Conn:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def execute(self, statement: Any, *args: Any, **kwargs: Any) -> _Rows:
        return _Rows(self._rows)


class _Engine:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    @contextmanager
    def connect(self) -> Iterator[_Conn]:
        yield _Conn(self._rows)


def _row(target_id: uuid.UUID, key: str, source_dir: str, depends_on: str | None) -> SimpleNamespace:
    return SimpleNamespace(
        target_id=target_id,
        key=key,
        source_dir=source_dir,
        state_key_ref=None,
        status="active",
        depends_on_ref=depends_on,
    )


def _route() -> Any:
    for route in projects_api.router.routes:
        if getattr(route, "path", None) == "/api/v1/projects/{slug}/stacks" and "GET" in getattr(route, "methods", ()):
            return route
    raise AssertionError("GET stacks route is not registered")


def _client(monkeypatch: pytest.MonkeyPatch, rows: list[Any], visible: set[uuid.UUID] | None) -> TestClient:
    ctx = project_context(role="read")
    route = _route()
    app = FastAPI()
    app.include_router(projects_api.router)
    # Replace only the auth dependency of this route with the fixed project context.
    for dependency in route.dependant.dependencies:
        app.dependency_overrides[dependency.call] = lambda: ctx
    monkeypatch.setattr(projects_api, "runtime_engine", lambda _request: _Engine(rows))
    monkeypatch.setattr(projects_api, "visible_target_ids", lambda _conn, _ctx, _mode: visible)
    return TestClient(app)


def test_stage_k02_stack_list_route_builds_its_schema_and_is_in_openapi(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _client(monkeypatch, rows=[], visible=None)

    # The app-level schema build must not raise; the unresolved reference used to fail here (/openapi.json 500).
    app = FastAPI()
    app.include_router(projects_api.router)
    openapi = app.openapi()
    operation = openapi["paths"][PATH_TEMPLATE]["get"]

    assert "200" in operation["responses"]
    # The 200 response is a typed list of StackOut, not an untyped list: the OpenAPI $ref must name StackOut.
    response_schema = operation["responses"]["200"]["content"]["application/json"]["schema"]
    assert response_schema["type"] == "array"
    assert response_schema["items"] == {"$ref": "#/components/schemas/StackOut"}
    # The named schema keeps the field names the web client reads.
    stack_properties = openapi["components"]["schemas"]["StackOut"]["properties"]
    assert set(stack_properties) == {"target_key", "source_dir", "state_key_ref", "status", "depends_on"}
    assert client.get(PATH).status_code == 200


def test_stage_k02_stack_list_returns_each_stack_with_its_dependency(monkeypatch: pytest.MonkeyPatch) -> None:
    target = uuid.uuid4()
    rows = [
        _row(target, "uat-main", "stacks/app", "uat-main:stacks/network"),
        _row(target, "uat-main", "stacks/network", None),
    ]
    response = _client(monkeypatch, rows=rows, visible=None).get(PATH)

    assert response.status_code == 200, response.text
    assert response.json() == [
        {
            "target_key": "uat-main",
            "source_dir": "stacks/app",
            "state_key_ref": None,
            "status": "active",
            "depends_on": "uat-main:stacks/network",
        },
        {
            "target_key": "uat-main",
            "source_dir": "stacks/network",
            "state_key_ref": None,
            "status": "active",
            "depends_on": None,
        },
    ]


def test_stage_k02_stack_list_omits_stacks_on_a_target_the_caller_cannot_read(monkeypatch: pytest.MonkeyPatch) -> None:
    visible_target = uuid.uuid4()
    hidden_target = uuid.uuid4()
    rows = [
        _row(visible_target, "uat-main", "stacks/network", None),
        _row(hidden_target, "prod-main", "stacks/app", None),
    ]
    response = _client(monkeypatch, rows=rows, visible={visible_target}).get(PATH)

    assert response.status_code == 200, response.text
    assert [item["target_key"] for item in response.json()] == ["uat-main"]
