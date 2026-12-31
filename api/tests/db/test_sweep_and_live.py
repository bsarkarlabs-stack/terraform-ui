"""B.6 sweep concurrency and B.7 live SSE reconnection on real PostgreSQL 16 (runtime role sbe_app).

- A sweeper that lost a race (StoreConflict) skips the request and never removes a clone it does not own.
- Two sweepers running at the same time recover each expired claim exactly once.
- A real uvicorn server streams events; a client that drops and reconnects with Last-Event-ID gets exactly the
  events it missed, once each, and then receives new events live without a manual refresh.
"""

from __future__ import annotations

import socket
import threading
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
import uvicorn
from sqlalchemy import Engine, insert, select

from app.auth.identity import Identity
from app.config import AppSettings
from app.db.schema import platform_events, project_memberships, projects, requests
from app.main import create_app
from app.services.requests_db import create_request, dashboard_actor
from app.services.workspace import Workspaces
from app.settings import McpSettings
from app.store.postgres_requests import PostgresRequestStore
from tests.db.helpers import insert_user, uid
from tests.db.stage_b_support import (
    GOOD_CONFIG,
    TTL,
    Clock,
    audit_actions,
    make_project,
    make_source_repo,
    make_target,
    make_user,
    queue_for,
)

PAST_EXPIRY = TTL + timedelta(minutes=1)


@pytest.fixture
def source(tmp_path: Path) -> Path:
    return make_source_repo(tmp_path)


def _new_request(engine: Engine, project: dict[str, Any], target: dict[str, Any]) -> str:
    """One request per target, so identical inputs never collide on the open-request rule."""
    user = make_user(engine, project, "requester")
    identity = Identity(user_id=user["id"], login=user["login"])
    with engine.begin() as conn:
        _, code, _ = create_request(
            conn,
            project_id=project["id"],
            actor=dashboard_actor(identity),
            idempotency_key=f"race-{uid()}",
            target_key=target["key"],
            operation="create",
            resource_type="aws_subnet",
            summary="Sweep race test",
            configuration=dict(GOOD_CONFIG),
        )
    return code


def _request_row(engine: Engine, code: str) -> Any:
    with engine.connect() as conn:
        return conn.execute(select(requests).where(requests.c.code == code)).one()


def test_t_b6_10_a_sweeper_that_lost_the_race_skips_the_request_and_keeps_the_new_clone(
    app_engine: Engine, tmp_path: Path, source: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    code = _new_request(app_engine, project, target)
    clock = Clock()
    work = tmp_path / "work"
    winner = queue_for(app_engine, work, source, frozenset({project["slug"]}), clock)
    loser = queue_for(app_engine, work, source, frozenset({project["slug"]}), clock)

    winner.claim(code, "agent-first")
    clock.advance(PAST_EXPIRY)
    # The loser reads the expired claim now and keeps that snapshot.
    stale = [r for r in PostgresRequestStore(app_engine, clock=clock).list_all() if r.id == code]
    assert len(stale) == 1
    winner.sweep_all()  # the winner recovers it first: Pending, clone removed
    assert code not in Workspaces(work, str(source)).list_request_folders()

    # A second agent claims it again and gets a fresh clone.
    winner.claim(code, "agent-second")
    assert code in Workspaces(work, str(source)).list_request_folders()

    monkeypatch.setattr(loser._store, "list_all", lambda: stale)
    result = loser.sweep_all()  # must not raise, and must not count the request as recovered

    assert result["recovered"] == 0
    assert _request_row(app_engine, code).state == "Claimed"  # the second agent still holds it
    assert code in Workspaces(work, str(source)).list_request_folders()  # the new clone was not removed
    assert audit_actions(app_engine, code).count("lease.expire") == 1  # the winner's expiry only


def test_t_b6_11_two_sweepers_recover_each_expired_claim_exactly_once(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    project = make_project(app_engine)
    clock = Clock()
    work = tmp_path / "work"
    codes = [_new_request(app_engine, project, make_target(app_engine, project)) for _ in range(8)]
    first = queue_for(app_engine, work, source, frozenset({project["slug"]}), clock)
    second = queue_for(app_engine, work, source, frozenset({project["slug"]}), clock)
    for index, code in enumerate(codes):
        first.claim(code, f"agent-{index}")
    clock.advance(PAST_EXPIRY)

    barrier = threading.Barrier(2)

    def sweep(queue: Any) -> dict[str, int]:
        barrier.wait()
        return queue.sweep_all()  # type: ignore[no-any-return]

    with ThreadPoolExecutor(max_workers=2) as pool:
        a = pool.submit(sweep, first)
        b = pool.submit(sweep, second)
        results = [a.result(timeout=60), b.result(timeout=60)]  # re-raises any exception from either sweeper

    assert sum(r["recovered"] for r in results) == len(codes)
    for code in codes:
        row = _request_row(app_engine, code)
        assert row.state == "Pending"
        assert audit_actions(app_engine, code).count("lease.expire") == 1
    assert Workspaces(work, str(source)).list_request_folders() == []


# --- live SSE over a real uvicorn server -------------------------------------------------------


def _app(tmp_path: Path, engine: Engine, login: str) -> Any:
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
    return create_app(mcp, app_settings=settings, engine=engine)


@contextmanager
def _live_server(app: Any) -> Iterator[str]:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", lifespan="on"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 15
    while not server.started:
        if time.monotonic() > deadline or not thread.is_alive():
            raise RuntimeError("uvicorn did not start")
        time.sleep(0.05)
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(timeout=15)


def _viewer(engine: Engine) -> dict[str, Any]:
    slug = f"live-{uid()}"
    login = f"live-user-{uid()}"
    user_id = insert_user(login, "Live")
    with engine.begin() as conn:
        project_id = conn.execute(insert(projects).values(slug=slug, name="Live").returning(projects.c.id)).scalar_one()
        conn.execute(insert(project_memberships).values(project_id=project_id, user_id=user_id, role="viewer"))
    return {"id": project_id, "slug": slug, "login": login}


def _emit(engine: Engine, project_id: Any, event_type: str) -> int:
    with engine.begin() as conn:
        return int(
            conn.execute(
                insert(platform_events)
                .values(
                    project_id=project_id,
                    event_type=event_type,
                    actor_type="system",
                    actor_id="live-test",
                    payload={"state": "Pending"},
                )
                .returning(platform_events.c.id)
            ).scalar_one()
        )


def _read_ids(base: str, slug: str, last_event_id: int | None, want: int) -> list[int]:
    """Open the stream like EventSource would, read `want` event ids, then drop the connection."""
    headers = {"Last-Event-ID": str(last_event_id)} if last_event_id is not None else {}
    ids: list[int] = []
    deadline = time.monotonic() + 20  # keep-alive comments keep the read open; the deadline makes a missing event fail
    with httpx.stream("GET", f"{base}/api/v1/projects/{slug}/events/stream", headers=headers, timeout=20) as resp:
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/event-stream")
        for line in resp.iter_lines():
            if time.monotonic() > deadline:
                break
            if line.startswith("id: "):
                ids.append(int(line[len("id: ") :]))
                if len(ids) == want:
                    break
    return ids


def test_t_b7_05_live_reconnect_replays_missed_events_once_then_pushes_new_ones(
    app_engine: Engine, tmp_path: Path
) -> None:
    project = _viewer(app_engine)
    other = _viewer(app_engine)
    first = _emit(app_engine, project["id"], "request.created")
    second = _emit(app_engine, project["id"], "request.claimed")

    with _live_server(_app(tmp_path, app_engine, project["login"])) as base:
        # 1. First connection sees everything so far.
        assert _read_ids(base, project["slug"], None, 2) == [first, second]

        # 2. Connection drops. Events arrive while the dashboard is disconnected, one in another project.
        third = _emit(app_engine, project["id"], "request.progress")
        _emit(app_engine, other["id"], "request.created")
        fourth = _emit(app_engine, project["id"], "request.diff_submitted")

        # 3. Reconnect with Last-Event-ID: exactly the missed events, each once, no other project's event.
        assert _read_ids(base, project["slug"], second, 2) == [third, fourth]

        # 4. Live push: a stream that is already open gets a new event without any reconnect or refresh.
        with ThreadPoolExecutor(max_workers=1) as pool:
            waiting = pool.submit(_read_ids, base, project["slug"], fourth, 1)
            time.sleep(0.5)
            fifth = _emit(app_engine, project["id"], "request.failed")
            assert waiting.result(timeout=20) == [fifth]


def test_t_b7_06_reconnect_after_more_than_200_events_sends_each_id_once(app_engine: Engine, tmp_path: Path) -> None:
    """More than the client's 200-id window: a reconnect from the middle replays exactly the rest, each id once."""
    project = _viewer(app_engine)
    rows = [
        {
            "project_id": project["id"],
            "event_type": "request.progress",
            "actor_type": "system",
            "actor_id": "live-test",
            "payload": {"state": "Pending", "n": n},
        }
        for n in range(250)
    ]
    with app_engine.begin() as conn:
        conn.execute(insert(platform_events), rows)
        ids = list(
            conn.execute(
                select(platform_events.c.id)
                .where(platform_events.c.project_id == project["id"])
                .order_by(platform_events.c.id)
            ).scalars()
        )
    assert len(ids) == 250 and len(set(ids)) == 250

    with _live_server(_app(tmp_path, app_engine, project["login"])) as base:
        everything = _read_ids(base, project["slug"], None, 250)
        assert everything == ids and len(set(everything)) == len(everything)

        # Reconnect after the 200th event: exactly the remaining 50, each once, in order.
        resumed = _read_ids(base, project["slug"], ids[199], 50)
        assert resumed == ids[200:]
