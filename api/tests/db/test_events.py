"""B.7 live updates on real PostgreSQL 16 (runtime role sbe_app): project-scoped event stream, replay after
Last-Event-ID, and no reads across projects. The streaming generator is tested directly with max_polls, so no test
has to hold an open HTTP stream."""

from __future__ import annotations

import asyncio
import json
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import Engine, insert

from app.config import AppSettings
from app.db.schema import platform_events, project_memberships, projects, users
from app.main import create_app
from app.routers.events_api import fetch_events, format_frame, parse_last_event_id, stream_events
from app.settings import McpSettings
from tests.db.helpers import admin_context, uid


def _project(engine: Engine, role: str | None = None) -> dict[str, Any]:
    """A fresh project. When role is given, a user with that role in the project, and the user's login."""
    slug = f"proj-{uid()}"
    login = f"user-{uid()}"
    with engine.begin() as conn:
        project_id = conn.execute(insert(projects).values(slug=slug, name="B7").returning(projects.c.id)).scalar_one()
        if role is not None:
            user_id = conn.execute(
                insert(users).values(login=login, display_name="B7").returning(users.c.id)
            ).scalar_one()
            conn.execute(insert(project_memberships).values(project_id=project_id, user_id=user_id, role=role))
    return {"id": project_id, "slug": slug, "login": login}


def _event(engine: Engine, project_id: Any, event_type: str = "request.created") -> int:
    with engine.begin() as conn:
        return int(
            conn.execute(
                insert(platform_events)
                .values(
                    project_id=project_id,
                    event_type=event_type,
                    actor_type="system",
                    actor_id="test",
                    payload={"state": "Pending"},
                )
                .returning(platform_events.c.id)
            ).scalar_one()
        )


def _client(tmp_path: Path, engine: Engine, login: str) -> TestClient:
    mcp = McpSettings(
        token=None,
        projects=frozenset(),
        work_dir=tmp_path,
        source_repo=None,
        lease_ttl=timedelta(minutes=15),
        seed_demo=False,
    )
    settings = AppSettings(
        app_env="local",
        database_url=None,
        auth_mode="local_test",
        dev_user_login=login,
        heartbeat_timeout=timedelta(seconds=120),
        sweep_interval=timedelta(seconds=15),
    )
    return TestClient(create_app(mcp, app_settings=settings, engine=engine))


def test_t_b7_01_last_event_id_and_frame_format() -> None:
    assert parse_last_event_id(None) == 0
    assert parse_last_event_id("") == 0
    assert parse_last_event_id("42") == 42
    for bad in ("abc", "-1", "1.5", "9" * 19):
        with pytest.raises(HTTPException) as refused:
            parse_last_event_id(bad)
        assert refused.value.status_code == 400

    event = {"id": 7, "type": "request.created", "payload": {"state": "Pending"}}
    frame = format_frame(event)
    lines = frame.split("\n")
    assert lines[0] == "id: 7"
    assert lines[1] == "event: request.created"
    assert lines[2].startswith("data: ")
    assert json.loads(lines[2][len("data: ") :]) == event
    assert frame.endswith("\n\n")


def test_t_b7_02_events_are_project_scoped_and_replay_after_a_cursor(app_engine: Engine) -> None:
    project_a = _project(app_engine)["id"]
    project_b = _project(app_engine)["id"]
    first = _event(app_engine, project_a)
    _event(app_engine, project_b)
    second = _event(app_engine, project_a, "request.claimed")
    third = _event(app_engine, project_a, "request.diff_submitted")

    everything = [event["id"] for event in fetch_events(app_engine, project_a, 0)]
    assert [event_id for event_id in everything if event_id in (first, second, third)] == [first, second, third]

    # A reconnect with Last-Event-ID sees only what it missed, and nothing from the other project.
    missed = [event["id"] for event in fetch_events(app_engine, project_a, second)]
    assert missed == [third]
    assert fetch_events(app_engine, project_b, third) == []


def test_t_b7_03_stream_sends_missed_events_then_stops_at_the_poll_limit(app_engine: Engine) -> None:
    project = _project(app_engine)["id"]
    earlier = _event(app_engine, project)
    later = _event(app_engine, project, "request.progress")
    other_project = _project(app_engine)["id"]
    _event(app_engine, other_project)

    async def collect(after: int) -> list[str]:
        return [
            frame
            async for frame in stream_events(
                app_engine,
                admin_context(app_engine, project),
                after,
                poll_seconds=0.001,
                keepalive_seconds=60,
                max_polls=2,
            )
        ]

    # Reconnect after the first event: only the later one is sent.
    frames = asyncio.run(collect(earlier))
    assert len(frames) == 1
    assert frames[0].startswith(f"id: {later}\nevent: request.progress\n")

    # Replay from the start: both events, in order, and nothing from the other project.
    replay = asyncio.run(collect(0))
    assert [frame.split("\n")[0] for frame in replay] == [f"id: {earlier}", f"id: {later}"]


def test_t_b7_04_stream_refuses_bad_cursors_and_outsiders(app_engine: Engine, tmp_path: Path) -> None:
    project = _project(app_engine, role="viewer")
    member_client = _client(tmp_path, app_engine, project["login"])
    # A member with a bad Last-Event-ID is refused before any stream starts.
    bad = member_client.get(f"/api/v1/projects/{project['slug']}/events/stream", headers={"Last-Event-ID": "abc"})
    assert bad.status_code == 400

    # A user with no membership in the project gets 404, the same answer as for a project that does not exist.
    outsider = _project(app_engine, role="viewer")
    outsider_client = _client(tmp_path, app_engine, outsider["login"])
    denied = outsider_client.get(f"/api/v1/projects/{project['slug']}/events/stream")
    assert denied.status_code == 404
