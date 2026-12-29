"""Live dashboard updates over Server-Sent Events (B.7).

GET /api/v1/projects/{slug}/events/stream sends the project's platform events in id order. The browser's
EventSource sends Last-Event-ID after a reconnect, and the stream replays everything after that id, so a
dropped connection loses nothing. Events are read from the persistent platform_events table, so a restart of the
API or the database does not lose them.

Rules:
- Project-scoped: require_project("read") decides access first. Other projects' events are never read.
- Target-scoped (B.2): an event is sent only when every target it names is visible to the caller, under the same
  rule the REST routes use (visible_target_keys). An event names a target through its payload "target" key or
  through the target of its request. A hidden event is never sent, so its target key is never sent either. Events
  that name no target are project-wide and are sent. Admins see everything.
- Visibility is read on every poll, inside the same snapshot as the events, so a membership change takes effect on
  the next poll. The caller's role is read again on every poll too: a demotion narrows what is sent on that poll,
  and a caller who is no longer allowed to read the project (membership removed, role without read, project not
  active) ends the stream with no event from that poll. EventSource then reconnects and gets the normal 404/403.
- Payloads are the sanitized payloads written by the services. This route adds no secrets and no raw rows.
- The polling loop is a plain async generator. Tests use max_polls to stop it; the route runs without a limit.
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import Connection, Engine, select, text

from app.auth.identity import runtime_engine
from app.auth.rbac import PERMISSIONS, ProjectContext, require_project, visible_target_keys
from app.db.schema import platform_events, project_memberships, projects, requests, targets

router = APIRouter(prefix="/api/v1/projects", tags=["events"])

BATCH_LIMIT = 100
POLL_SECONDS = 1.0
KEEPALIVE_SECONDS = 15.0


def parse_last_event_id(value: str | None) -> int:
    """Last-Event-ID is the id of the last event the client saw. Anything that is not a non-negative integer is
    refused, so a bad header cannot make the query scan unexpected ids. Only ASCII digits are accepted: non-ASCII
    digits such as superscripts pass isdigit() but make int() fail, which would be a 500."""
    if value is None or value == "":
        return 0
    if not value.isascii() or not value.isdigit() or len(value) > 18:
        raise HTTPException(status_code=400, detail="Last-Event-ID must be a non-negative integer")
    return int(value)


def _named_target_keys(request_target: str | None, payload: dict[str, Any]) -> frozenset[str]:
    """Every target key an event names: its request's target and the payload's "target" key. Anything that is not
    a string is kept as its text, so an unexpected value can only match a key the caller may read, never bypass."""
    keys: set[str] = set()
    if request_target is not None:
        keys.add(request_target)
    if "target" in payload and payload["target"] is not None:
        keys.add(str(payload["target"]))
    return frozenset(keys)


def event_visible(target_keys: frozenset[str], visible: frozenset[str] | None) -> bool:
    """The stream's rule for one event: every target it names must be visible. None means all targets (admins).
    An event that names no target is project-wide and is visible."""
    return visible is None or target_keys <= visible


def _event_rows(
    conn: Connection, project_id: uuid.UUID, after_id: int, limit: int
) -> list[tuple[dict[str, Any], frozenset[str]]]:
    """Events with id greater than after_id, oldest first, each with the target keys it names."""
    rows = conn.execute(
        select(
            platform_events.c.id,
            platform_events.c.event_type,
            platform_events.c.actor_type,
            platform_events.c.payload,
            platform_events.c.created_at,
            requests.c.code.label("request_code"),
            targets.c.key.label("request_target"),
        )
        .outerjoin(requests, requests.c.id == platform_events.c.request_id)
        .outerjoin(targets, targets.c.id == requests.c.target_id)
        .where(platform_events.c.project_id == project_id, platform_events.c.id > after_id)
        .order_by(platform_events.c.id)
        .limit(limit)
    ).all()
    result: list[tuple[dict[str, Any], frozenset[str]]] = []
    for row in rows:
        payload = dict(row.payload)
        event = {
            "id": int(row.id),
            "type": row.event_type,
            "actor_type": row.actor_type,
            "request_id": row.request_code,
            "created_at": row.created_at.isoformat(),
            "payload": payload,
        }
        result.append((event, _named_target_keys(row.request_target, payload)))
    return result


def fetch_events(
    engine: Engine, project_id: uuid.UUID, after_id: int, limit: int = BATCH_LIMIT
) -> list[dict[str, Any]]:
    """Events for one project with id greater than after_id, oldest first, with no target filter.

    Internal reader for the services and tests. The live stream never uses it; it uses fetch_events_snapshot."""
    with engine.connect() as conn:
        return [event for event, _keys in _event_rows(conn, project_id, after_id, limit)]


@dataclass(frozen=True)
class PollSnapshot:
    """What one poll read. allowed is False when the caller may no longer read the project; then events and visible
    are empty and the stream ends. role is the caller's current role, and visible is built from it (None: all)."""

    events: list[tuple[dict[str, Any], frozenset[str]]]
    running: frozenset[int]
    allowed: bool
    role: str | None
    visible: frozenset[str] | None


def current_read_role(conn: Connection, ctx: ProjectContext) -> str | None:
    """The caller's role in the project right now, or None when the caller may not read it. The rules are the ones
    require_project applies: the project is active, the caller has a membership, and the role has the read
    permission. The project is matched by id, which the stream context already fixed at connect time."""
    active = conn.execute(
        select(projects.c.id).where(projects.c.id == ctx.project_id, projects.c.status == "active")
    ).scalar_one_or_none()
    if active is None:
        return None
    role: str | None = conn.execute(
        select(project_memberships.c.role).where(
            project_memberships.c.project_id == ctx.project_id,
            project_memberships.c.user_id == ctx.identity.user_id,
        )
    ).scalar_one_or_none()
    if role is None or role not in PERMISSIONS["read"]:
        return None
    return role


def fetch_events_snapshot(engine: Engine, ctx: ProjectContext, after_id: int, limit: int = BATCH_LIMIT) -> PollSnapshot:
    """Events, the ids of the transactions still running, the caller's current role and the target keys that role may
    read (None: all).

    All of them are read in one REPEATABLE READ transaction, so they describe the same moment. The visibility uses the
    fresh role, never the role the stream was opened with."""
    with engine.connect() as conn:
        conn.execution_options(isolation_level="REPEATABLE READ")
        with conn.begin():
            running = frozenset(
                int(row[0])
                for row in conn.execute(text("SELECT CAST(x AS text) FROM pg_snapshot_xip(pg_current_snapshot()) AS x"))
            )
            role = current_read_role(conn, ctx)
            if role is None:
                return PollSnapshot(events=[], running=running, allowed=False, role=None, visible=None)
            visible = visible_target_keys(conn, dataclasses.replace(ctx, role=role), "read")
            events = _event_rows(conn, ctx.project_id, after_id, limit)
    return PollSnapshot(events=events, running=running, allowed=True, role=role, visible=visible)


def format_frame(event: dict[str, Any]) -> str:
    """One SSE frame. The id line lets EventSource send Last-Event-ID after a reconnect."""
    data = json.dumps(event, separators=(",", ":"), sort_keys=True)
    return f"id: {event['id']}\nevent: {event['type']}\ndata: {data}\n\n"


async def stream_events(
    engine: Engine,
    ctx: ProjectContext,
    after_id: int,
    *,
    poll_seconds: float = POLL_SECONDS,
    keepalive_seconds: float = KEEPALIVE_SECONDS,
    max_polls: int | None = None,
) -> AsyncIterator[str]:
    """Yield SSE frames for new events the caller may see. A comment line is sent now and then so proxies keep the
    stream open.

    Ids come from a sequence, so a transaction can commit a lower id after a higher one is visible. An event is
    therefore sent only when every transaction that was still running when it became visible has finished. Events go
    out in id order: a held event holds back the later ones too. A lower id from a transaction that started later
    cannot be below an event that was already visible, because the sequence only grows.

    An event the caller may not see is consumed in the same order (the cursor moves past it, so replay and the id
    sequence stay the same for everything else) but it is not sent."""
    cursor = after_id
    # Event id -> the transactions still running when the event was first seen. Only held events are kept here.
    holds: dict[int, frozenset[int]] = {}
    idle = 0.0
    polls = 0
    while max_polls is None or polls < max_polls:
        polls += 1
        snapshot = await asyncio.to_thread(fetch_events_snapshot, engine, ctx, cursor)
        if not snapshot.allowed:
            return  # the caller may no longer read this project: send nothing from this poll and end the stream
        running = snapshot.running
        sent = False
        for event, target_keys in snapshot.events:
            event_id = event["id"]
            waiting_for = holds.setdefault(event_id, running)
            if waiting_for & running:
                break  # a transaction that may still commit a lower id is running; hold this event and later ones
            holds.pop(event_id, None)
            cursor = event_id
            sent = True
            if event_visible(target_keys, snapshot.visible):
                yield format_frame(event)
        if sent:
            idle = 0.0
            continue
        idle += poll_seconds
        if idle >= keepalive_seconds:
            idle = 0.0
            yield ": keep-alive\n\n"
        await asyncio.sleep(poll_seconds)


@router.get("/{slug}/events/stream")
async def events_stream(
    request: Request,
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
    ctx: ProjectContext = Depends(require_project("read")),
) -> StreamingResponse:
    after_id = parse_last_event_id(last_event_id)
    engine = runtime_engine(request)
    return StreamingResponse(
        stream_events(engine, ctx, after_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
