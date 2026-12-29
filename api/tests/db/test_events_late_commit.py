"""C6-5 / B.7 late commits on real PostgreSQL 16 (runtime role sbe_app).

Event ids come from an identity column, so a transaction that takes a lower id can commit after a higher id has
already been streamed. The stream must still deliver it. A fresh stream (no cursor) starts at the current head, so a
page load does not replay the project history. A reconnect re-reads a bounded window below its cursor; the client
drops what it already handled. The startup recovery pass (B.6) is checked for running when the app starts.
"""

from __future__ import annotations

import asyncio
import threading
from datetime import timedelta
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import Engine, insert

from app.config import AppSettings
from app.db.schema import platform_events
from app.main import create_app
from app.routers.events_api import stream_events
from app.services.request_queue import RequestQueue
from app.settings import McpSettings
from tests.db.test_events import _event, _project


def _frame_id(frame: str) -> int:
    first_line = frame.split("\n")[0]
    assert first_line.startswith("id: "), frame
    return int(first_line[len("id: ") :])


def _event_ids(frames: list[str]) -> list[int]:
    """Ids of the event frames only (keep-alive comments and the bare resume marker are not events)."""
    return [_frame_id(frame) for frame in frames if "\nevent: " in frame]


def test_t_b7_06_an_event_committed_after_a_higher_id_is_still_streamed(app_engine: Engine) -> None:
    project = _project(app_engine)["id"]
    with app_engine.connect() as slow:
        transaction = slow.begin()
        # The slow transaction takes the lower id and does not commit yet.
        late_id = int(
            slow.execute(
                insert(platform_events)
                .values(
                    project_id=project,
                    event_type="request.claimed",
                    actor_type="system",
                    actor_id="test",
                    payload={},
                )
                .returning(platform_events.c.id)
            ).scalar_one()
        )
        # A second transaction takes a higher id and commits first.
        early_id = _event(app_engine, project)
        assert early_id > late_id

        async def scenario() -> list[str]:
            stream = stream_events(app_engine, project, 0, poll_seconds=0.001, keepalive_seconds=60, max_polls=4)
            frames = [await stream.__anext__()]  # the higher id is sent first
            transaction.commit()  # the lower id becomes visible after the stream has moved past it
            frames += [frame async for frame in stream]
            return frames

        frames = asyncio.run(scenario())

    assert _event_ids(frames) == [early_id, late_id]


def test_t_b7_07_a_fresh_stream_starts_at_the_head_and_sends_only_new_events(app_engine: Engine) -> None:
    project = _project(app_engine)["id"]
    _event(app_engine, project)  # history from before the page opened: must not be replayed

    async def scenario() -> list[str]:
        # keepalive_seconds is tiny, so the stream yields a comment while it waits. That gives the test a point
        # at which to write a new event after the stream has started.
        stream = stream_events(app_engine, project, None, poll_seconds=0.001, keepalive_seconds=0.001, max_polls=6)
        frames = [await stream.__anext__()]
        new_id = _event(app_engine, project, "request.progress")
        frames += [frame async for frame in stream]
        assert _event_ids(frames) == [new_id]
        return frames

    asyncio.run(scenario())


def test_t_b7_08_reconnect_rereads_a_bounded_window_once_and_skips_the_cursor(app_engine: Engine) -> None:
    project = _project(app_engine)["id"]
    before = _event(app_engine, project)
    cursor = _event(app_engine, project, "request.claimed")
    after = _event(app_engine, project, "request.diff_submitted")
    other_project = _project(app_engine)["id"]
    _event(app_engine, other_project)  # ids in the window that belong to another project are never sent

    async def collect(from_cursor: int) -> list[str]:
        return [
            frame
            async for frame in stream_events(
                app_engine, project, from_cursor, poll_seconds=0.001, keepalive_seconds=60, max_polls=4
            )
        ]

    # The client already has `cursor`. The earlier event is re-read (the client drops it if it was handled), the
    # cursor itself is not sent again, and each event is sent once even though the window is read on every poll.
    frames = asyncio.run(collect(cursor))
    assert _event_ids(frames) == [before, after]


def test_t_b6_12_app_startup_runs_the_recovery_pass(app_engine: Engine, tmp_path: Path) -> None:
    ran = threading.Event()
    original = RequestQueue.sweep_all

    def recording_sweep(self: RequestQueue) -> dict[str, int]:
        ran.set()
        return original(self)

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
        dev_user_login="startup-test",
        heartbeat_timeout=timedelta(seconds=120),
        sweep_interval=timedelta(seconds=15),
    )
    app: Any = create_app(mcp, app_settings=settings, engine=app_engine)
    previous = RequestQueue.sweep_all
    RequestQueue.sweep_all = recording_sweep  # type: ignore[method-assign]
    try:
        with TestClient(app) as client:
            # The first pass is started by the lifespan. The test waits until it has actually run, then checks that
            # the app answers requests.
            assert ran.wait(timeout=10), "the startup recovery pass did not run"
            assert client.get("/health").status_code == 200
    finally:
        RequestQueue.sweep_all = previous  # type: ignore[method-assign]
