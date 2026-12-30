"""Integrations session list on real PostgreSQL 16 (owner decision on the session cap).

Live sessions (active, fresh heartbeat) are on GET /agents. Disconnected and ended sessions are on GET /agents/history.
Both are paged with page and page_size (default 25, at most 100) and send X-Total-Count. Labels here: connected,
disconnected, ended (busy and background: test_agent_work_status.py). Nothing is deleted: the session
count is the same before and after the reads.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, func, select, update

from app.db.schema import agent_sessions
from tests.db.helpers import new_agent, new_session
from tests.db.test_requests_api import _client, _project


def _session(
    engine: Engine, project: dict[str, Any], *, status: str = "active", heartbeat: datetime | None = None
) -> str:
    now = datetime.now(UTC)
    with engine.begin() as conn:
        agent_id = new_agent(conn, project["project_id"])
        session_id = new_session(conn, project["project_id"], agent_id)
        values: dict[str, Any] = {"status": status, "last_heartbeat_at": heartbeat or now}
        if status == "closed":
            values["ended_at"] = now  # the schema requires ended_at for a closed session
        conn.execute(update(agent_sessions).where(agent_sessions.c.id == session_id).values(**values))
    return str(session_id)


def _count(engine: Engine, project: dict[str, Any]) -> int:
    with engine.connect() as conn:
        value: int = conn.execute(
            select(func.count()).select_from(agent_sessions).where(agent_sessions.c.project_id == project["project_id"])
        ).scalar_one()
    return value


def test_live_sessions_are_on_the_live_list_and_the_rest_on_the_history(tmp_path: Path, app_engine: Engine) -> None:
    project = _project(app_engine, "requester")
    live = _session(app_engine, project)
    stale = _session(app_engine, project, heartbeat=datetime.now(UTC) - timedelta(hours=1))
    lost = _session(app_engine, project, status="lost")
    ended = _session(app_engine, project, status="closed")
    before = _count(app_engine, project)

    with _client(tmp_path, app_engine, project["login"]) as client:
        live_page = client.get(f"/api/v1/projects/{project['slug']}/agents")
        history = client.get(f"/api/v1/projects/{project['slug']}/agents/history")

    assert live_page.status_code == 200, live_page.text
    assert live_page.headers["X-Total-Count"] == "1"
    assert [(row["session_id"], row["status_label"]) for row in live_page.json()] == [(live, "connected")]

    assert history.status_code == 200, history.text
    assert history.headers["X-Total-Count"] == "3"
    labels = {row["session_id"]: row["status_label"] for row in history.json()}
    assert labels == {stale: "disconnected", lost: "disconnected", ended: "ended"}
    # The existing fields are still there for each row.
    row = history.json()[0]
    assert {"name", "execution_mode", "session_status", "last_heartbeat_at", "heartbeat_fresh"} <= set(row)

    assert _count(app_engine, project) == before  # no session was deleted or changed by the reads
    assert before == 4


def test_the_live_list_pages_with_25_by_default_and_a_page_size_of_its_own(tmp_path: Path, app_engine: Engine) -> None:
    project = _project(app_engine, "requester")
    created = [_session(app_engine, project) for _ in range(26)]
    base = f"/api/v1/projects/{project['slug']}/agents"

    with _client(tmp_path, app_engine, project["login"]) as client:
        first = client.get(base)
        second = client.get(f"{base}?page=2")
        small = client.get(f"{base}?page=3&page_size=10")
        too_big = client.get(f"{base}?page_size=101")

    assert first.headers["X-Total-Count"] == "26"
    assert len(first.json()) == 25
    assert len(second.json()) == 1
    assert len(small.json()) == 6  # items 21 to 26 of 26
    paged_ids = [row["session_id"] for row in first.json()] + [row["session_id"] for row in second.json()]
    assert sorted(paged_ids) == sorted(created)
    assert too_big.status_code == 400  # the app maps request validation errors to 400 (main.py)
