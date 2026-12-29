"""Target visibility on GET /targets and GET /events/stream, and safe Last-Event-ID parsing.

Restricted targets (those with target memberships) are visible only to their members, using the same rule as the
request routes (visible_target_ids). These tests use fakes, so they need no PostgreSQL.
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import HTTPException
from sqlalchemy.dialects import postgresql

from app.auth.rbac import ProjectContext
from app.routers import events_api, projects_api
from app.routers.events_api import event_visible, parse_last_event_id, stream_events

PROJECT_ID = uuid.UUID("00000000-0000-4000-8000-000000000001")
OPEN_TARGET = uuid.UUID("00000000-0000-4000-8000-0000000000a1")
HIDDEN_TARGET = uuid.UUID("00000000-0000-4000-8000-0000000000b2")


def _ctx(role: str = "requester") -> ProjectContext:
    return ProjectContext(project_id=PROJECT_ID, slug="demo", identity=None, role=role)  # type: ignore[arg-type]


class _FakeResult:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def all(self) -> list[Any]:
        return list(self._rows)


class _FakeConn:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def execute(self, _statement: Any) -> _FakeResult:
        return _FakeResult(self._rows)


class _FakeEngine:
    def __init__(self, rows: list[Any] | None = None) -> None:
        self._rows = rows or []

    @contextmanager
    def connect(self) -> Iterator[_FakeConn]:
        yield _FakeConn(self._rows)


def _target_row(target_id: uuid.UUID, key: str) -> SimpleNamespace:
    return SimpleNamespace(
        id=target_id,
        key=key,
        label=key.title(),
        environment="dev",
        region_label="eu-west-1",
        status="active",
    )


# --- GET /targets ------------------------------------------------------------------------------------------------


def test_list_targets_hides_a_restricted_target_from_a_member_who_is_not_on_it(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = _FakeEngine([_target_row(OPEN_TARGET, "open-dev"), _target_row(HIDDEN_TARGET, "secret-prod")])
    monkeypatch.setattr(projects_api, "runtime_engine", lambda request: engine)
    calls: list[str] = []

    def fake_visible(conn: Any, ctx: ProjectContext, permission: str) -> set[uuid.UUID]:
        calls.append(permission)
        return {OPEN_TARGET}  # the open target only; the restricted one lists this caller as no member

    monkeypatch.setattr(projects_api, "visible_target_ids", fake_visible)

    listed = projects_api.list_targets(request=None, ctx=_ctx())  # type: ignore[arg-type]

    assert [target.key for target in listed] == ["open-dev"]
    assert calls == ["read"]
    assert set(listed[0].model_dump()) == {"key", "label", "environment", "region_label", "status"}


def test_list_targets_shows_every_target_to_an_admin(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = _FakeEngine([_target_row(OPEN_TARGET, "open-dev"), _target_row(HIDDEN_TARGET, "secret-prod")])
    monkeypatch.setattr(projects_api, "runtime_engine", lambda request: engine)
    # visible_target_ids returns None for an admin, meaning no filter.
    monkeypatch.setattr(projects_api, "visible_target_ids", lambda conn, ctx, permission: None)

    listed = projects_api.list_targets(request=None, ctx=_ctx("admin"))  # type: ignore[arg-type]

    assert [target.key for target in listed] == ["open-dev", "secret-prod"]


# --- GET /events/stream: target filter ----------------------------------------------------------------------------


def _event(event_id: int, target_id: uuid.UUID | None, event_type: str = "request.progress") -> dict[str, Any]:
    return {
        "id": event_id,
        "type": event_type,
        "actor_type": "agent",
        "request_id": f"req-{event_id:04d}",
        "created_at": "2026-12-29T10:00:00+00:00",
        "payload": {"progress": f"text for event {event_id}"},
        "target_id": target_id,
    }


def _collect(engine: Any, after_id: int, ctx: ProjectContext | None, max_polls: int) -> list[str]:
    async def run() -> list[str]:
        frames: list[str] = []
        stream: AsyncIterator[str] = stream_events(
            engine,
            PROJECT_ID,
            after_id,
            poll_seconds=0,
            keepalive_seconds=60,
            max_polls=max_polls,
            ctx=ctx,
        )
        async for frame in stream:
            frames.append(frame)
        return frames

    return asyncio.run(run())


def test_stream_sends_only_events_on_targets_the_caller_may_read(monkeypatch: pytest.MonkeyPatch) -> None:
    batches = [[_event(1, OPEN_TARGET), _event(2, HIDDEN_TARGET), _event(3, None, "agent.connected")]]
    cursors: list[int] = []

    def fake_fetch(engine: Any, project_id: uuid.UUID, after_id: int, limit: int = 100) -> list[dict[str, Any]]:
        cursors.append(after_id)
        return batches.pop(0) if batches else []

    monkeypatch.setattr(events_api, "fetch_events", fake_fetch)
    monkeypatch.setattr(events_api, "_visible_targets", lambda engine, ctx: {OPEN_TARGET})

    frames = _collect(object(), 0, _ctx(), max_polls=2)

    assert [frame.split("\n")[0] for frame in frames] == ["id: 1", "id: 3"]
    assert "target_id" not in "".join(frames)  # the internal field never reaches the client
    assert "req-0002" not in "".join(frames)  # the hidden request code is not sent


def test_stream_moves_its_cursor_past_hidden_events(monkeypatch: pytest.MonkeyPatch) -> None:
    # Only hidden events in the first batch: the next poll must start after them, not re-read them forever.
    batches = [[_event(5, HIDDEN_TARGET), _event(6, HIDDEN_TARGET)], [_event(7, OPEN_TARGET)]]
    cursors: list[int] = []

    def fake_fetch(engine: Any, project_id: uuid.UUID, after_id: int, limit: int = 100) -> list[dict[str, Any]]:
        cursors.append(after_id)
        return batches.pop(0) if batches else []

    monkeypatch.setattr(events_api, "fetch_events", fake_fetch)
    monkeypatch.setattr(events_api, "_visible_targets", lambda engine, ctx: {OPEN_TARGET})

    frames = _collect(object(), 0, _ctx(), max_polls=2)

    assert cursors == [0, 6]
    assert [frame.split("\n")[0] for frame in frames] == ["id: 7"]


def test_stream_sends_every_target_event_to_an_admin(monkeypatch: pytest.MonkeyPatch) -> None:
    batches = [[_event(1, OPEN_TARGET), _event(2, HIDDEN_TARGET)]]

    def fake_fetch(engine: Any, project_id: uuid.UUID, after_id: int, limit: int = 100) -> list[dict[str, Any]]:
        return batches.pop(0) if batches else []

    monkeypatch.setattr(events_api, "fetch_events", fake_fetch)
    monkeypatch.setattr(events_api, "_visible_targets", lambda engine, ctx: None)

    frames = _collect(object(), 0, _ctx("admin"), max_polls=1)

    assert [frame.split("\n")[0] for frame in frames] == ["id: 1", "id: 2"]


def test_event_visibility_rule() -> None:
    assert event_visible(HIDDEN_TARGET, None) is True  # admin
    assert event_visible(OPEN_TARGET, {OPEN_TARGET}) is True
    assert event_visible(HIDDEN_TARGET, {OPEN_TARGET}) is False
    assert event_visible(None, {OPEN_TARGET}) is True  # project-level event, no target


def test_events_query_joins_the_request_target_and_the_inventory_target() -> None:
    compiled = str(events_api._events_query(PROJECT_ID, 0, 10).compile(dialect=postgresql.dialect()))
    assert "requests.target_id" in compiled
    assert "targets.key" in compiled


# --- Last-Event-ID -----------------------------------------------------------------------------------------------


@pytest.mark.parametrize("value", [None, "", "0", "42", "9" * 18])
def test_plain_ascii_ids_are_parsed(value: str | None) -> None:
    expected = 0 if value in (None, "", "0") else int(value)
    assert parse_last_event_id(value) == expected


@pytest.mark.parametrize(
    "value",
    [
        "\u00b2",  # superscript two: isdigit() is true, int() fails (the old 500)
        "1\u00b9\u00b2",  # superscript digits inside a number
        "\u0664\u0662",  # Arabic-Indic digits
        "\uff14\uff12",  # full-width digits
        "abc",
        "-1",
        "+4",
        "1.5",
        " 7",
        "9" * 19,  # too long for a BIGINT id
    ],
)
def test_bad_last_event_id_is_refused_with_400(value: str) -> None:
    with pytest.raises(HTTPException) as refused:
        parse_last_event_id(value)
    assert refused.value.status_code == 400


def test_superscript_last_event_id_is_refused_with_400_not_500(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, Any] = {}

    def fake_stream(engine: Any, project_id: uuid.UUID, after_id: int, **kwargs: Any) -> AsyncIterator[str]:
        seen["after_id"] = after_id
        seen["ctx"] = kwargs.get("ctx")

        async def empty() -> AsyncIterator[str]:
            if False:  # pragma: no cover - makes this an async generator with no frames
                yield ""

        return empty()

    monkeypatch.setattr(events_api, "runtime_engine", lambda request: object())
    monkeypatch.setattr(events_api, "stream_events", fake_stream)
    ctx = _ctx()

    with pytest.raises(HTTPException) as refused:
        asyncio.run(events_api.events_stream(request=None, last_event_id="\u00b2", ctx=ctx))  # type: ignore[arg-type]

    assert refused.value.status_code == 400
    assert seen == {}  # no stream is started for a refused header


def test_valid_last_event_id_reaches_the_stream_with_the_caller_context(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, Any] = {}

    def fake_stream(engine: Any, project_id: uuid.UUID, after_id: int, **kwargs: Any) -> AsyncIterator[str]:
        seen["after_id"] = after_id
        seen["ctx"] = kwargs.get("ctx")

        async def empty() -> AsyncIterator[str]:
            if False:  # pragma: no cover - makes this an async generator with no frames
                yield ""

        return empty()

    monkeypatch.setattr(events_api, "runtime_engine", lambda request: object())
    monkeypatch.setattr(events_api, "stream_events", fake_stream)
    ctx = _ctx()

    response = asyncio.run(events_api.events_stream(request=None, last_event_id="42", ctx=ctx))  # type: ignore[arg-type]

    assert response.media_type == "text/event-stream"
    assert seen == {"after_id": 42, "ctx": ctx}
