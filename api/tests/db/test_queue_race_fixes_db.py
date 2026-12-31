"""B4 and B12 on real PostgreSQL 16 (runtime role sbe_app). Not run in this worktree: no PostgreSQL was reachable.

- B4: two concurrent creates with the same idempotency key. The loser waits on the unique index, then replays the
  winner's stored record (created False), instead of reporting a 409.
- B12: marking a session lost writes an agent.lost audit row in the same transaction.
"""

from __future__ import annotations

import threading
import time
import uuid
from datetime import timedelta
from pathlib import Path
from typing import Any

from fastapi import HTTPException
from sqlalchemy import Engine, select

from app.auth.identity import Identity
from app.db.schema import audit_events, requests
from app.services.requests_db import create_request, dashboard_actor, scoped_idempotency_key
from app.store.postgres_requests import PostgresRequestStore
from tests.db.helpers import uid
from tests.db.stage_b_support import (
    GOOD_CONFIG,
    Clock,
    make_project,
    make_source_repo,
    make_target,
    make_user,
    queue_for,
)


def _create_kwargs(project: dict[str, Any], target: dict[str, Any], user: dict[str, Any], key: str) -> dict[str, Any]:
    return {
        "project_id": project["id"],
        "actor": dashboard_actor(Identity(user_id=user["id"], login=user["login"])),
        "idempotency_key": key,
        "target_key": target["key"],
        "operation": "create",
        "resource_type": "aws_subnet",
        "summary": "B4 race",
        "configuration": dict(GOOD_CONFIG),
    }


def test_b4_a_concurrent_create_with_the_same_key_replays_the_winner(app_engine: Engine) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    user = make_user(app_engine, project, "requester")
    kwargs = _create_kwargs(project, target, user, f"b4-{uid()}")

    winner_conn = app_engine.connect()
    winner_id, winner_code, winner_created = create_request(winner_conn, **kwargs)  # not committed yet
    assert winner_created is True

    outcome: dict[str, Any] = {}

    def loser() -> None:
        try:
            with app_engine.begin() as conn:
                outcome["result"] = create_request(conn, **kwargs)
        except HTTPException as exc:
            outcome["error"] = exc

    worker = threading.Thread(target=loser)
    worker.start()
    time.sleep(0.5)  # the loser reaches the unique index on (project, idempotency key) and waits for the winner
    winner_conn.commit()
    winner_conn.close()
    worker.join(timeout=60)

    assert not worker.is_alive()
    assert "error" not in outcome, outcome.get("error")
    replay_id, replay_code, replay_created = outcome["result"]
    assert replay_id == winner_id
    assert replay_code == winner_code
    assert replay_created is False
    with app_engine.connect() as conn:
        rows = conn.execute(
            select(requests.c.id).where(
                requests.c.project_id == project["id"],
                requests.c.idempotency_key == scoped_idempotency_key(kwargs["actor"], kwargs["idempotency_key"]),
            )
        ).all()
    assert len(rows) == 1


def _request_uuid(engine: Engine, code: str) -> uuid.UUID:
    with engine.connect() as conn:
        return uuid.UUID(str(conn.execute(select(requests.c.id).where(requests.c.code == code)).scalar_one()))


def test_b12_marking_a_session_lost_writes_an_agent_lost_audit_row(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    user = make_user(app_engine, project, "requester")
    with app_engine.begin() as conn:
        _, code, _ = create_request(conn, **_create_kwargs(project, target, user, f"b12-{uid()}"))
    clock = Clock()
    queue = queue_for(app_engine, tmp_path / "work", make_source_repo(tmp_path), frozenset({project["slug"]}), clock)
    queue.claim(code, "agent-quiet")
    clock.advance(timedelta(seconds=200))
    store = PostgresRequestStore(app_engine, clock=clock)

    assert store.mark_lost_sessions(clock() - timedelta(seconds=120)) == 1

    with app_engine.connect() as conn:
        rows = conn.execute(
            select(
                audit_events.c.actor_type,
                audit_events.c.actor_id,
                audit_events.c.target_type,
                audit_events.c.outcome,
                audit_events.c.detail,
            ).where(audit_events.c.action == "agent.lost", audit_events.c.request_id == _request_uuid(app_engine, code))
        ).all()
    assert len(rows) == 1
    assert (rows[0].actor_type, rows[0].actor_id, rows[0].target_type, rows[0].outcome) == (
        "system",
        "platform",
        "agent_session",
        "allowed",
    )
    assert rows[0].detail == {"state": "lost"}
    # A second pass finds no active session, so no second status change and no second audit row.
    assert store.mark_lost_sessions(clock() - timedelta(seconds=120)) == 0
