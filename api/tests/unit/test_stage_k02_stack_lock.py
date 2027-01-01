"""Stage K, K-2 (stack creation lock): unit-tier order check for the defect found in static review of f98cb74.

add_stack reads the existing dependency edges, runs the cycle check and inserts the new stack. Two concurrent POST
/stacks requests could both pass the cycle check and together form a loop. The fix takes the project lock first, inside
the same transaction, so the edge read, the cycle check and the insert all run under one lock.

These tests record every statement in the order the router runs it, with no database. The two-process proof needs
PostgreSQL and lives in tests/db/test_stage_k02_stack_concurrency.py.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from fastapi import HTTPException

from app.routers import project_admin_api as api
from tests.unit.test_stage_k_support import project_context, request_for, spy_audit

Event = tuple[str, str]


class _Result:
    def __init__(self, scalar: Any) -> None:
        self._scalar = scalar

    def scalar_one_or_none(self) -> Any:
        return self._scalar

    def scalar_one(self) -> Any:
        return self._scalar

    def all(self) -> list[Any]:
        return []


class _RecordingConn:
    """Records each statement as SQL text, so the order of the router's queries can be checked."""

    def __init__(self, events: list[Event], scalar: Any) -> None:
        self._events = events
        self._scalar = scalar

    def execute(self, statement: Any, *args: Any, **kwargs: Any) -> _Result:
        self._events.append(("sql", str(statement)))
        return _Result(self._scalar)


class _RecordingEngine:
    def __init__(self, events: list[Event], scalar: Any) -> None:
        self._events = events
        self._scalar = scalar

    @contextmanager
    def begin(self) -> Iterator[_RecordingConn]:
        self._events.append(("begin", ""))
        yield _RecordingConn(self._events, self._scalar)
        self._events.append(("commit", ""))

    @contextmanager
    def connect(self) -> Iterator[_RecordingConn]:
        # The source read of stack create (stack_admin.stack_dirs_in_source) opens a plain connection first. It is
        # not a transaction, so nothing is recorded for it: the lock-order checks below are unchanged.
        yield _RecordingConn([], self._scalar)


def _first(events: list[Event], predicate: Callable[[Event], bool]) -> int:
    for index, event in enumerate(events):
        if predicate(event):
            return index
    raise AssertionError(f"no matching event in {events!r}")


def _is_project_lock(event: Event) -> bool:
    return event[0] == "sql" and "FOR UPDATE" in event[1] and "projects" in event[1]


def _is_edge_read(event: Event) -> bool:
    return event[0] == "sql" and "stack_dependencies" in event[1] and "FOR UPDATE" not in event[1]


def _is_stack_insert(event: Event) -> bool:
    return event[0] == "sql" and event[1].lstrip().startswith("INSERT INTO stacks")


@pytest.fixture
def events() -> list[Event]:
    return []


@pytest.fixture
def audit_calls(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    monkeypatch.setattr(
        api,
        "stack_dirs_in_source",
        lambda _read, **_kwargs: frozenset({"stacks/network", "stacks/app"}),
    )
    monkeypatch.setattr(api, "require_stack_in_source", lambda _source_dir, _stacks: None)
    return spy_audit(monkeypatch)


def _spy_cycle(monkeypatch: pytest.MonkeyPatch, events: list[Event], *, creates_cycle: bool) -> None:
    def spy(edges: dict[str, str], stack: str, depends_on: str) -> bool:
        events.append(("cycle_check", stack))
        return creates_cycle

    monkeypatch.setattr(api, "dependency_creates_cycle", spy)


def test_stage_k02_stack_create_takes_the_project_lock_before_the_edge_read_and_cycle_check(
    monkeypatch: pytest.MonkeyPatch,
    events: list[Event],
    audit_calls: list[dict[str, Any]],
) -> None:
    _spy_cycle(monkeypatch, events, creates_cycle=False)
    body = api.StackIn(target_key="uat-main", source_dir="stacks/app", depends_on="uat-main:stacks/network")

    response = api.add_stack(
        body=body,
        request=request_for(_RecordingEngine(events, uuid.uuid4())),
        ctx=project_context(),
    )

    assert response.depends_on == "uat-main:stacks/network"
    assert events[0] == ("begin", "")
    lock = _first(events, _is_project_lock)
    assert lock == 1, "the project lock must be the first statement inside the transaction"
    edge_read = _first(events, _is_edge_read)
    cycle_check = _first(events, lambda event: event[0] == "cycle_check")
    insert = _first(events, _is_stack_insert)
    assert lock < edge_read < cycle_check < insert
    assert events[-1] == ("commit", "")
    assert [call["action"] for call in audit_calls] == ["stack.create"]


def test_stage_k02_a_cyclic_stack_is_still_refused_with_400_and_nothing_is_written(
    monkeypatch: pytest.MonkeyPatch,
    events: list[Event],
    audit_calls: list[dict[str, Any]],
) -> None:
    _spy_cycle(monkeypatch, events, creates_cycle=True)
    body = api.StackIn(target_key="uat-main", source_dir="stacks/network", depends_on="uat-main:stacks/app")

    with pytest.raises(HTTPException) as refused:
        api.add_stack(body=body, request=request_for(_RecordingEngine(events, uuid.uuid4())), ctx=project_context())

    assert refused.value.status_code == 400
    assert refused.value.detail == {"field": "depends_on", "reason": "This dependency would create a cycle."}
    assert _first(events, _is_project_lock) < _first(events, lambda event: event[0] == "cycle_check")
    assert not any(_is_stack_insert(event) for event in events)
    assert ("commit", "") not in events
    assert audit_calls == []


def test_stage_k02_a_stack_without_a_dependency_still_takes_the_lock_first(
    monkeypatch: pytest.MonkeyPatch,
    events: list[Event],
    audit_calls: list[dict[str, Any]],
) -> None:
    _spy_cycle(monkeypatch, events, creates_cycle=False)
    body = api.StackIn(target_key="uat-main", source_dir="stacks/network")

    response = api.add_stack(
        body=body,
        request=request_for(_RecordingEngine(events, uuid.uuid4())),
        ctx=project_context(),
    )

    assert response.depends_on is None
    assert _first(events, _is_project_lock) == 1
    assert not any(event[0] == "cycle_check" for event in events)
    assert _first(events, _is_stack_insert) > 1
