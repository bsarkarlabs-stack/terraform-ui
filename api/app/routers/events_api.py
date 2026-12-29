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
from sqlalchemy import Connection, Engine, select, text

from app.auth.identity import runtime_engine
from app.auth.rbac import ProjectContext, require_project
from app.db.schema import platform_events, requests

router = APIRouter(prefix="/api/v1/projects", tags=["events"])

BATCH_LIMIT = 100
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


def _event_rows(conn: Connection, project_id: uuid.UUID, after_id: int, limit: int) -> list[dict[str, Any]]:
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


def fetch_events(
    engine: Engine, project_id: uuid.UUID, after_id: int, limit: int = BATCH_LIMIT
) -> list[dict[str, Any]]:
    """Events for one project with id greater than after_id, oldest first."""
    with engine.connect() as conn:
        return _event_rows(conn, project_id, after_id, limit)


def fetch_events_snapshot(
    engine: Engine, project_id: uuid.UUID, after_id: int, limit: int = BATCH_LIMIT
) -> tuple[list[dict[str, Any]], frozenset[int]]:
    """Events visible in one snapshot, and the ids of the transactions still running in that same snapshot.

    Both are read in one REPEATABLE READ transaction, so they describe the same moment."""
    with engine.connect() as conn:
        conn.execution_options(isolation_level="REPEATABLE READ")
        with conn.begin():
            running = frozenset(
                int(row[0])
                for row in conn.execute(text("SELECT CAST(x AS text) FROM pg_snapshot_xip(pg_current_snapshot()) AS x"))
            )
            events = _event_rows(conn, project_id, after_id, limit)
    return events, running


def format_frame(event: dict[str, Any]) -> str:
    """One SSE frame. The id line lets EventSource send Last-Event-ID after a reconnect."""
    data = json.dumps(event, separators=(",", ":"), sort_keys=True)
    return f"id: {event['id']}\nevent: {event['type']}\ndata: {data}\n\n"


async def stream_events(
    engine: Engine,
    project_id: uuid.UUID,
    after_id: int,
    *,
    poll_seconds: float = POLL_SECONDS,
    keepalive_seconds: float = KEEPALIVE_SECONDS,
    max_polls: int | None = None,
) -> AsyncIterator[str]:
    """Yield SSE frames for new events. A comment line is sent now and then so proxies keep the stream open.

    Ids come from a sequence, so a transaction can commit a lower id after a higher one is visible. An event is
    therefore sent only when every transaction that was still running when it became visible has finished. Events go
    out in id order: a held event holds back the later ones too. A lower id from a transaction that started later
    cannot be below an event that was already visible, because the sequence only grows."""
    cursor = after_id
    # Event id -> the transactions still running when the event was first seen. Only held events are kept here.
    holds: dict[int, frozenset[int]] = {}
    idle = 0.0
    polls = 0
    while max_polls is None or polls < max_polls:
        polls += 1
        batch, running = await asyncio.to_thread(fetch_events_snapshot, engine, project_id, cursor)
        sent = False
        for event in batch:
            event_id = event["id"]
            waiting_for = holds.setdefault(event_id, running)
            if waiting_for & running:
                break  # a transaction that may still commit a lower id is running; hold this event and later ones
            holds.pop(event_id, None)
            cursor = event_id
            sent = True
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
        stream_events(engine, ctx.project_id, after_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
