"""K05 onboarding disconnect. Host only. Flag `onboarding_edit`, role checks, audit rows, no outside call.

The flag is registered here only if app.feature_flags does not already hold it, so this file runs before and after
the flag is added to the registry. The router is mounted on the test app, not through app.routers.extensions.
"""

from __future__ import annotations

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
from app.feature_flags import FEATURES, Feature

FEATURES.setdefault("onboarding_edit", Feature("K05", "Onboarding edit and disconnect"))

from app.main import create_app  # noqa: E402
from app.routers.onboarding_edit_api import router as onboarding_edit_router  # noqa: E402
from app.services.connections import list_references, reset_connections, save_reference  # noqa: E402
from app.store.requests import InMemoryRequestStore  # noqa: E402

ADMIN = Identity(uuid.UUID(int=1), "test-admin", True)
PROJECT_ID = uuid.UUID(int=9)


@pytest.fixture(autouse=True)
def _reset() -> Iterator[None]:
    reset_connections()
    yield
    reset_connections()


class _Recorder:
    def __init__(self) -> None:
        self.statements: list[Any] = []


class _Scalar:
    def __init__(self, value: Any) -> None:
        self._value = value

    def scalar_one_or_none(self) -> Any:
        return self._value


class _Conn:
    def __init__(self, recorder: _Recorder, answers: list[Any]) -> None:
        self._recorder = recorder
        self._answers = answers

    def execute(self, statement: Any, *args: Any, **kwargs: Any) -> _Scalar:
        del args, kwargs
        self._recorder.statements.append(statement)
        return _Scalar(self._answers.pop(0) if self._answers else None)


class _Engine:
    """Records every statement. `answers` feeds the real require_project lookups: the project id, then the role."""

    def __init__(self, recorder: _Recorder, answers: list[Any] | None = None) -> None:
        self._recorder = recorder
        self._answers = answers

    @contextmanager
    def begin(self) -> Iterator[_Conn]:
        yield _Conn(self._recorder, self._answers if self._answers is not None else [])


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


def _client(recorder: _Recorder, *enabled: str, role: str = "admin", real_rbac: bool = False) -> TestClient:
    answers: list[Any] = [PROJECT_ID, role]
    app = create_app(
        store=InMemoryRequestStore(),
        app_settings=_settings(*enabled),
        engine=_Engine(recorder, answers if real_rbac else None),  # type: ignore[arg-type]
    )
    app.include_router(onboarding_edit_router)
    app.dependency_overrides[current_identity] = lambda: ADMIN
    ctx = ProjectContext(project_id=PROJECT_ID, slug="demo", identity=ADMIN, role=role)

    def _ctx() -> ProjectContext:
        return ctx

    if real_rbac:
        # The real require_project runs here: its project and membership lookups are answered by the fake engine.
        return TestClient(app)
    for route in app.routes:
        stack = [getattr(route, "dependant", None)]
        while stack:
            current = stack.pop()
            if current is None:
                continue
            for sub in current.dependencies:
                if getattr(sub.call, "__qualname__", "").startswith("require_project.<locals>.dependency"):
                    app.dependency_overrides[sub.call] = _ctx
                stack.append(sub)
    return TestClient(app)


def _audit_count(recorder: _Recorder) -> int:
    tables = [getattr(statement, "table", None) for statement in recorder.statements]
    return sum(1 for table in tables if table is not None and table.name == "audit_events")


def test_flag_off_answers_not_found_and_keeps_the_reference() -> None:
    save_reference(project="demo", kind="git", label="app-repo", reference="repo-ref-one")
    recorder = _Recorder()
    response = _client(recorder).delete("/api/v1/projects/demo/onboarding-connections/git/app-repo")
    assert response.status_code == 404
    assert [row["label"] for row in list_references(project="demo")] == ["app-repo"]
    assert _audit_count(recorder) == 0


def test_admin_disconnects_one_reference_and_writes_one_allowed_audit_row() -> None:
    save_reference(project="demo", kind="git", label="app-repo", reference="repo-ref-one")
    save_reference(project="demo", kind="aws", label="prod-read", reference="role-ref-one")
    recorder = _Recorder()
    response = _client(recorder, "onboarding_edit").delete("/api/v1/projects/demo/onboarding-connections/git/app-repo")
    assert response.status_code == 204
    assert [row["label"] for row in list_references(project="demo")] == ["prod-read"]
    assert _audit_count(recorder) == 1


def test_missing_reference_is_refused_with_a_refused_audit_row_and_nothing_removed() -> None:
    save_reference(project="demo", kind="git", label="app-repo", reference="repo-ref-one")
    recorder = _Recorder()
    response = _client(recorder, "onboarding_edit").delete("/api/v1/projects/demo/onboarding-connections/git/unknown")
    assert response.status_code == 404
    assert [row["label"] for row in list_references(project="demo")] == ["app-repo"]
    assert _audit_count(recorder) == 1


def test_another_projects_reference_is_never_removed() -> None:
    save_reference(project="other", kind="git", label="app-repo", reference="other-ref")
    recorder = _Recorder()
    response = _client(recorder, "onboarding_edit").delete("/api/v1/projects/demo/onboarding-connections/git/app-repo")
    assert response.status_code == 404
    assert [row["reference"] for row in list_references(project="other")] == ["other-ref"]


def test_viewer_role_is_refused_and_the_reference_is_kept() -> None:
    save_reference(project="demo", kind="git", label="app-repo", reference="repo-ref-one")
    recorder = _Recorder()
    response = _client(recorder, "onboarding_edit", role="viewer", real_rbac=True).delete(
        "/api/v1/projects/demo/onboarding-connections/git/app-repo"
    )
    assert response.status_code == 403
    assert [row["label"] for row in list_references(project="demo")] == ["app-repo"]


def test_unknown_kind_is_refused_before_any_change() -> None:
    save_reference(project="demo", kind="git", label="app-repo", reference="repo-ref-one")
    recorder = _Recorder()
    response = _client(recorder, "onboarding_edit").delete("/api/v1/projects/demo/onboarding-connections/ftp/app-repo")
    assert response.status_code == 404
    assert [row["label"] for row in list_references(project="demo")] == ["app-repo"]
