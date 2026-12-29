"""Shared fakes for the Stage K unit tests. No database, no network.

A fake engine returns canned results from every query and records nothing. The audit helper `record` is replaced by a
spy in each test that needs it, so a test can check what would have been audited without a database.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any

import pytest

from app.auth.identity import Identity
from app.auth.rbac import ProjectContext
from app.routers import project_admin_api


class FakeResult:
    def __init__(self, scalar: Any, row: Any) -> None:
        self._scalar = scalar
        self._row = row

    def scalar_one_or_none(self) -> Any:
        return self._scalar

    def scalar_one(self) -> Any:
        return self._scalar

    def first(self) -> Any:
        return self._row

    def one_or_none(self) -> Any:
        return self._row


class FakeConn:
    def __init__(self, scalar: Any = None, row: Any = None) -> None:
        self._scalar = scalar
        self._row = row

    def execute(self, statement: Any, *args: Any, **kwargs: Any) -> FakeResult:
        return FakeResult(self._scalar, self._row)


class FakeEngine:
    def __init__(self, scalar: Any = None, row: Any = None) -> None:
        self._conn = FakeConn(scalar, row)

    @contextmanager
    def begin(self) -> Iterator[FakeConn]:
        yield self._conn


def request_for(engine: Any) -> Any:
    """The part of a FastAPI Request that runtime_engine reads."""
    return SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(engine=engine)))


def identity(login: str = "project-admin", platform_admin: bool = False) -> Identity:
    return Identity(user_id=uuid.uuid4(), login=login, platform_admin=platform_admin)


def project_context(role: str = "admin", login: str = "project-admin") -> ProjectContext:
    return ProjectContext(project_id=uuid.uuid4(), slug="stage-k-unit", identity=identity(login), role=role)


def spy_audit(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Replaces the audit helper used by the project admin router. Each call's keyword arguments are kept."""
    calls: list[dict[str, Any]] = []

    def spy(conn: Any, **kwargs: Any) -> None:
        calls.append(kwargs)

    monkeypatch.setattr(project_admin_api, "record", spy)
    return calls
