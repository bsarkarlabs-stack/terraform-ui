"""Live dashboard updates over Server-Sent Events (B.7).

GET /api/v1/projects/{slug}/events/stream sends the project's platform events in id order. The browser's
EventSource sends Last-Event-ID after a reconnect, and the stream replays everything after that id, so a
dropped connection loses nothing. Events are read from the persistent platform_events table, so a restart of the
API or the database does not lose them.

Rules:
- Project-scoped: require_project("read") decides access first. Other projects' events are never read.
- Payloads are the sanitized payloads written by the services. This route adds no secrets and no raw rows.
- The polling loop is a plain async generator. Tests use max_polls to stop it; the route runs without a limit.
"""

from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import Engine, func, select

from app.auth.identity import runtime_engine
from app.auth.rbac import ProjectContext, require_project
from app.db.schema import platform_events, requests

router = APIRouter(prefix="/api/v1/projects", tags=["events"])

BATCH_LIMIT = 100
# Ids below the cursor that are read again on every poll. An event whose transaction took a lower id and committed
# late is still inside this window, so it is sent once it becomes visible (C6-5). The page drops ids it has handled.
LATE_WINDOW = 200
POLL_SECONDS = 1.0
KEEPALIVE_SECONDS = 15.0


def parse_last_event_id(value: str | None) -> int:
    """Last-Event-ID is the id of the last event the client saw. Anything that is not a non-negative integer is
    refused, so a bad header cannot make the query scan unexpected ids."""
    if value is None or value == "":
        return 0
    if not value.isdigit() or len(value) > 18:
        raise HTTPException(status_code=400, detail="Last-Event-ID must be a non-negative integer")
    return int(value)


def fetch_events(
    engine: Engine, project_id: uuid.UUID, after_id: int, limit: int = BATCH_LIMIT
) -> list[dict[str, Any]]:
    """Events for one project with id greater than after_id, oldest first."""
    with engine.connect() as conn:
        rows = conn.execute(
            select(
                platform_events.c.id,
                platform_events.c.event_type,
                platform_events.c.actor_type,
                platform_events.c.payload,
                platform_events.c.created_at,
                requests.c.code.label("request_code"),
            )
            .outerjoin(requests, requests.c.id == platform_events.c.request_id)
            .where(platform_events.c.project_id == project_id, platform_events.c.id > after_id)
            .order_by(platform_events.c.id)
            .limit(limit)
        ).all()
    return [
        {
            "id": int(row.id),
            "type": row.event_type,
            "actor_type": row.actor_type,
            "request_id": row.request_code,
            "created_at": row.created_at.isoformat(),
            "payload": dict(row.payload),
        }
        for row in rows
    ]


def format_frame(event: dict[str, Any]) -> str:
    """One SSE frame. The id line lets EventSource send Last-Event-ID after a reconnect."""
    data = json.dumps(event, separators=(",", ":"), sort_keys=True)
    return f"id: {event['id']}\nevent: {event['type']}\ndata: {data}\n\n"


def fetch_head(engine: Engine, project_id: uuid.UUID) -> int:
    """The newest event id of the project, or 0 when it has none."""
    with engine.connect() as conn:
        head = conn.execute(
            select(func.max(platform_events.c.id)).where(platform_events.c.project_id == project_id)
        ).scalar_one()
    return int(head or 0)


async def stream_events(
    engine: Engine,
    project_id: uuid.UUID,
    after_id: int | None,
    *,
    poll_seconds: float = POLL_SECONDS,
    keepalive_seconds: float = KEEPALIVE_SECONDS,
    max_polls: int | None = None,
) -> AsyncIterator[str]:
    """Yield SSE frames for new events. A comment line is sent now and then so proxies keep the stream open.

    after_id None is a fresh stream (no Last-Event-ID). It starts at the current head, so a page load does not replay
    the project's history. A bare `id:` line tells the browser where to resume if it reconnects before any event.
    A stream with a cursor (after_id) sends the events after it and re-reads the LATE_WINDOW ids below it on every
    poll. Each event is sent at most once per connection."""
    if after_id is None:
        cursor = await asyncio.to_thread(fetch_head, engine, project_id)
        # Events already visible at connect time are not sent. Only the window below the head is needed here.
        visible = await asyncio.to_thread(fetch_events, engine, project_id, max(0, cursor - LATE_WINDOW), LATE_WINDOW)
        delivered = {event["id"] for event in visible}
        yield f"id: {cursor}\n\n"
    else:
        cursor = after_id
        delivered = {after_id}  # the client already has its cursor event
    idle = 0.0
    polls = 0
    while max_polls is None or polls < max_polls:
        polls += 1
        low = max(0, cursor - LATE_WINDOW)
        batch = await asyncio.to_thread(fetch_events, engine, project_id, low, LATE_WINDOW + BATCH_LIMIT)
        sent = False
        for event in batch:
            if event["id"] in delivered:
                continue
            delivered.add(event["id"])
            cursor = max(cursor, event["id"])
            sent = True
            yield format_frame(event)
        # Ids at or below the new window floor can no longer be re-read, so they are forgotten (bounded set).
        floor = max(0, cursor - LATE_WINDOW)
        delivered = {event_id for event_id in delivered if event_id > floor}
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
    # No Last-Event-ID is a fresh stream (starts at the head). A value, including 0, is a cursor.
    after_id = None if last_event_id is None or last_event_id == "" else parse_last_event_id(last_event_id)
    engine = runtime_engine(request)
    return StreamingResponse(
        stream_events(engine, ctx.project_id, after_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
