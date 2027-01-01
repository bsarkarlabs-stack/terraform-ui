"""Target visibility on GET /targets and GET /events/stream, and safe Last-Event-ID parsing.

The stream has no list or export route; replay is Last-Event-ID. The same rules against real PostgreSQL 16 are in
tests/db/test_target_sse_authz.py and tests/db/test_stream_role_revocation.py.

Restricted targets (those with target memberships) are visible only to their members, using the same rule as the
request routes (visible_target_ids). These tests use fakes, so they need no PostgreSQL.
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import HTTPException
from sqlalchemy.dialects import postgresql

from app.auth.rbac import ProjectContext
from app.routers import events_api, projects_api
from app.routers.events_api import PollSnapshot, event_visible, parse_last_event_id, stream_events

PROJECT_ID = uuid.UUID("00000000-0000-4000-8000-000000000001")
OPEN_TARGET = uuid.UUID("00000000-0000-4000-8000-0000000000a1")
HIDDEN_TARGET = uuid.UUID("00000000-0000-4000-8000-0000000000b2")


def _ctx(role: str = "requester") -> ProjectContext:
    return ProjectContext(project_id=PROJECT_ID, slug="demo", identity=None, role=role)  # type: ignore[arg-type]


class _FakeResult:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def __iter__(self) -> Iterator[Any]:
        return iter(self._rows)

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
        environment_name=key,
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
    assert set(listed[0].model_dump()) == {"key", "label", "environment", "environment_name", "region_label", "status"}


def test_list_targets_shows_every_target_to_an_admin(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = _FakeEngine([_target_row(OPEN_TARGET, "open-dev"), _target_row(HIDDEN_TARGET, "secret-prod")])
    monkeypatch.setattr(projects_api, "runtime_engine", lambda request: engine)
    # visible_target_ids returns None for an admin, meaning no filter.
    monkeypatch.setattr(projects_api, "visible_target_ids", lambda conn, ctx, permission: None)

    listed = projects_api.list_targets(request=None, ctx=_ctx("admin"))  # type: ignore[arg-type]

    assert [target.key for target in listed] == ["open-dev", "secret-prod"]


# --- GET /events/stream: target filter ----------------------------------------------------------------------------

OPEN_KEY = "open-dev"
HIDDEN_KEY = "secret-prod"
VISIBLE = frozenset({OPEN_KEY})


class _RecordingConn(_FakeConn):
    def __init__(self, rows: list[Any]) -> None:
        super().__init__(rows)
        self.statements: list[Any] = []

    def execute(self, statement: Any) -> _FakeResult:
        self.statements.append(statement)
        return super().execute(statement)


def _event_row(
    event_id: int,
    request_target: str | None,
    event_type: str = "request.progress",
    payload_target: str | None = None,
) -> SimpleNamespace:
    payload = {"progress": f"text for event {event_id}"}
    if payload_target is not None:
        payload["target"] = payload_target
    return SimpleNamespace(
        id=event_id,
        event_type=event_type,
        actor_type="agent",
        request_code=f"req-{event_id:04d}",
        created_at=datetime(2026, 12, 29, 10, tzinfo=UTC),
        payload=payload,
        request_target=request_target,
    )


def _events(*rows: SimpleNamespace) -> list[tuple[dict[str, Any], frozenset[str]]]:
    """The rows as the real reader turns them into (event, named target keys)."""
    return events_api._event_rows(_FakeConn(list(rows)), PROJECT_ID, 0, 100)  # type: ignore[arg-type]


def _snapshot(
    events: list[tuple[dict[str, Any], frozenset[str]]],
    visible: frozenset[str] | None,
    role: str | None = "requester",
) -> PollSnapshot:
    return PollSnapshot(events=events, running=frozenset(), allowed=role is not None, role=role, visible=visible)


def _feed(monkeypatch: pytest.MonkeyPatch, snapshots: list[PollSnapshot], ctx: ProjectContext) -> list[int]:
    """Serve one snapshot per poll. Returns the cursor of each poll, and checks the caller's own context is used."""
    cursors: list[int] = []

    def fake_snapshot(engine: Any, seen_ctx: ProjectContext, after_id: int, limit: int = 100) -> PollSnapshot:
        assert seen_ctx is ctx
        cursors.append(after_id)
        return snapshots.pop(0) if snapshots else _snapshot([], frozenset())

    monkeypatch.setattr(events_api, "fetch_events_snapshot", fake_snapshot)
    return cursors


def _collect(ctx: ProjectContext, max_polls: int, after_id: int = 0) -> list[str]:
    async def run() -> list[str]:
        stream: AsyncIterator[str] = stream_events(
            object(),  # type: ignore[arg-type]
            ctx,
            after_id,
            poll_seconds=0,
            keepalive_seconds=60,
            max_polls=max_polls,
        )
        return [frame async for frame in stream]

    return asyncio.run(run())


def _ids(frames: list[str]) -> list[str]:
    return [frame.split("\n")[0] for frame in frames]


def test_stream_sends_only_events_on_targets_the_caller_may_read(monkeypatch: pytest.MonkeyPatch) -> None:
    events = _events(
        _event_row(1, OPEN_KEY),
        _event_row(2, HIDDEN_KEY),
        _event_row(3, None, "agent.connected"),
        _event_row(4, None, "inventory.updated", payload_target=HIDDEN_KEY),  # named only by the payload
        _event_row(5, OPEN_KEY, payload_target=HIDDEN_KEY),  # one visible and one hidden name
    )
    ctx = _ctx()
    _feed(monkeypatch, [_snapshot(events, VISIBLE)], ctx)

    frames = _collect(ctx, max_polls=2)

    assert _ids(frames) == ["id: 1", "id: 3"]
    sent = "".join(frames)
    assert "target_id" not in sent and "request_target" not in sent  # internal fields never reach the client
    assert HIDDEN_KEY not in sent
    assert not any(code in sent for code in ("req-0002", "req-0004", "req-0005"))


def test_stream_replay_after_last_event_id_is_filtered_the_same_way(monkeypatch: pytest.MonkeyPatch) -> None:
    ctx = _ctx()
    cursors = _feed(
        monkeypatch, [_snapshot(_events(_event_row(9, HIDDEN_KEY), _event_row(10, OPEN_KEY)), VISIBLE)], ctx
    )

    frames = _collect(ctx, max_polls=1, after_id=8)

    assert cursors == [8]
    assert _ids(frames) == ["id: 10"]
    assert "req-0009" not in "".join(frames)


def test_stream_moves_its_cursor_past_hidden_events(monkeypatch: pytest.MonkeyPatch) -> None:
    # Only hidden events in the first batch: the next poll must start after them, not re-read them forever.
    ctx = _ctx()
    cursors = _feed(
        monkeypatch,
        [
            _snapshot(_events(_event_row(5, HIDDEN_KEY), _event_row(6, HIDDEN_KEY)), VISIBLE),
            _snapshot(_events(_event_row(7, OPEN_KEY)), VISIBLE),
        ],
        ctx,
    )

    frames = _collect(ctx, max_polls=2)

    assert cursors == [0, 6]
    assert _ids(frames) == ["id: 7"]


def test_stream_sends_every_target_event_to_an_admin(monkeypatch: pytest.MonkeyPatch) -> None:
    ctx = _ctx("admin")
    events = _events(_event_row(1, OPEN_KEY), _event_row(2, HIDDEN_KEY))
    _feed(monkeypatch, [_snapshot(events, None, "admin")], ctx)

    assert _ids(_collect(ctx, max_polls=1)) == ["id: 1", "id: 2"]


def test_stream_applies_a_target_revocation_on_the_next_poll(monkeypatch: pytest.MonkeyPatch) -> None:
    ctx = _ctx()
    _feed(
        monkeypatch,
        [
            _snapshot(_events(_event_row(1, HIDDEN_KEY)), frozenset({OPEN_KEY, HIDDEN_KEY})),
            _snapshot(_events(_event_row(2, HIDDEN_KEY), _event_row(3, OPEN_KEY)), VISIBLE),
        ],
        ctx,
    )

    assert _ids(_collect(ctx, max_polls=2)) == ["id: 1", "id: 3"]


def test_stream_ends_with_nothing_more_when_read_access_is_revoked(monkeypatch: pytest.MonkeyPatch) -> None:
    ctx = _ctx()
    revoked = PollSnapshot(
        events=_events(_event_row(2, OPEN_KEY)), running=frozenset(), allowed=False, role=None, visible=None
    )  # even if a denied snapshot carried events and "no filter", none may be sent
    cursors = _feed(monkeypatch, [_snapshot(_events(_event_row(1, OPEN_KEY)), VISIBLE), revoked], ctx)

    frames = _collect(ctx, max_polls=5)

    assert _ids(frames) == ["id: 1"]
    assert cursors == [0, 1]  # no poll after the denial


class _SnapshotConn(_RecordingConn):
    def execution_options(self, **options: Any) -> None:
        assert options == {"isolation_level": "REPEATABLE READ"}

    @contextmanager
    def begin(self) -> Iterator[None]:
        yield


class _SnapshotEngine:
    def __init__(self) -> None:
        self.conn = _SnapshotConn([])

    @contextmanager
    def connect(self) -> Iterator[_SnapshotConn]:
        yield self.conn


@pytest.mark.parametrize("current_role", ["viewer", None])
def test_snapshot_uses_the_current_role_not_the_role_at_connect(
    monkeypatch: pytest.MonkeyPatch, current_role: str | None
) -> None:
    roles_used: list[tuple[str, uuid.UUID, str]] = []

    def fake_keys(conn: Any, ctx: ProjectContext, permission: str) -> frozenset[str]:
        roles_used.append((ctx.role, ctx.project_id, permission))
        return VISIBLE

    monkeypatch.setattr(events_api, "current_read_role", lambda conn, ctx: current_role)
    monkeypatch.setattr(events_api, "visible_target_keys", fake_keys)
    engine = _SnapshotEngine()

    snapshot = events_api.fetch_events_snapshot(engine, _ctx("admin"), 0)  # type: ignore[arg-type]

    if current_role is None:
        assert (snapshot.allowed, snapshot.events, roles_used) == (False, [], [])
        assert len(engine.conn.statements) == 1  # only the running-transactions read: no event is read
    else:
        assert (snapshot.allowed, snapshot.visible) == (True, VISIBLE)
        assert roles_used == [("viewer", PROJECT_ID, "read")]


def test_event_visibility_rule() -> None:
    hidden, shown = frozenset({HIDDEN_KEY}), frozenset({OPEN_KEY})
    assert event_visible(hidden, None) is True  # admin
    assert event_visible(shown, VISIBLE) is True
    assert event_visible(hidden, VISIBLE) is False
    assert event_visible(hidden | shown, VISIBLE) is False  # every named target must be visible
    assert event_visible(hidden, frozenset()) is False
    assert event_visible(frozenset(), VISIBLE) is True  # project-level event, no target


def test_events_query_is_project_scoped_and_joins_the_request_target_and_the_inventory_target() -> None:
    conn = _RecordingConn([])
    events_api._event_rows(conn, PROJECT_ID, 41, 10)  # type: ignore[arg-type]

    (statement,) = conn.statements
    compiled = statement.compile(dialect=postgresql.dialect())
    sql = str(compiled)
    assert "requests.id = platform_events.request_id" in sql
    assert "targets.id = requests.target_id" in sql
    assert "targets.key" in sql
    assert "platform_events.project_id = " in sql and "platform_events.id > " in sql
    assert PROJECT_ID in compiled.params.values() and 41 in compiled.params.values()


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

    def fake_stream(engine: Any, ctx: ProjectContext, after_id: int) -> AsyncIterator[str]:
        seen["after_id"] = after_id
        seen["ctx"] = ctx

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

    def fake_stream(engine: Any, ctx: ProjectContext, after_id: int) -> AsyncIterator[str]:
        seen["after_id"] = after_id
        seen["ctx"] = ctx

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
