"""Stage E, first half (E.7 and E.8) on real PostgreSQL 16: heartbeat and lost sessions, progress events, the diff
record, the live-update event, and the rule that the patch text never reaches the database.

- E7-1 and T-E7-01: a heartbeat updates the session timestamp and keeps the session active; progress is one event
  under the 2048-byte payload limit.
- T-E7-02: no heartbeat past the timeout marks the session lost, the claim stays until its lease ends, and then the
  request returns to Pending with its job queued again.
- E8-1 and T-E8-01: the submitted diff has a code_revisions row (sequence, changed files, SHA-256) and a file under
  work/_diffs/.
- E8-2 and T-E8-02: the request.diff_submitted event is in the same snapshot the live stream reads after the submit.
- T-E8-03: the patch text is absent from platform_events and audit_events.
"""

from __future__ import annotations

import hashlib
import json
from datetime import timedelta
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP
from sqlalchemy import Engine, func, select

from app.auth.identity import Identity
from app.db.schema import agent_sessions, audit_events, code_revisions, jobs, leases, platform_events, requests
from app.routers.events_api import fetch_events_snapshot
from app.services.activity import ActivityLog
from app.services.request_queue import RequestQueue
from app.services.requests_db import create_request, dashboard_actor
from tests.db.helpers import admin_context, uid
from tests.db.stage_b_support import (
    GOOD_CONFIG,
    Clock,
    build_agent_mcp,
    call_tool,
    make_project,
    make_source_repo,
    make_target,
    make_user,
    queue_for,
)


def _setup(engine: Engine, tmp_path: Path, clock: Clock) -> tuple[dict[str, Any], FastMCP, RequestQueue, Path]:
    """A project with one dashboard request, and the MCP server and queue that serve it."""
    project = make_project(engine)
    target = make_target(engine, project)
    user = make_user(engine, project, "requester")
    with engine.begin() as conn:
        request_id, code, _ = create_request(
            conn,
            project_id=project["id"],
            actor=dashboard_actor(Identity(user_id=user["id"], login=user["login"])),
            idempotency_key=f"e7-{uid()}",
            target_key=target["key"],
            operation="create",
            resource_type="aws_subnet",
            summary="Heartbeat and diff check",
            configuration=dict(GOOD_CONFIG),
        )
    source = make_source_repo(tmp_path)
    work = tmp_path / "work"
    queue = queue_for(engine, work, source, frozenset({project["slug"]}), clock)
    mcp = build_agent_mcp(queue, ActivityLog(work), engine)
    return {"id": project["id"], "slug": project["slug"], "request_id": request_id, "code": code}, mcp, queue, work


def test_e7_1_and_t_e7_01_heartbeat_keeps_the_session_active_and_progress_is_one_bounded_event(
    app_engine: Engine, tmp_path: Path
) -> None:
    """E7-1 and T-E7-01: a heartbeat moves the session's last heartbeat to now and keeps it active, so the lost-session
    sweep does not mark it. A progress line is stored as request.progress, with a payload under 2048 bytes."""
    clock = Clock()
    project, mcp, queue, _ = _setup(app_engine, tmp_path, clock)
    call_tool(mcp, "claim_request", request_id=project["code"], holder="cursor-owner")

    clock.advance(timedelta(minutes=1))
    call_tool(mcp, "heartbeat", request_id=project["code"])
    call_tool(
        mcp,
        "report_progress",
        request_id=project["code"],
        message="Editing subnet.tf",
        percent=50,
    )

    with app_engine.connect() as conn:
        session = conn.execute(
            select(agent_sessions.c.status, agent_sessions.c.last_heartbeat_at)
            .join(leases, leases.c.agent_session_id == agent_sessions.c.id)
            .where(leases.c.request_id == project["request_id"])
        ).one()
        progress = (
            conn.execute(
                select(platform_events.c.payload).where(
                    platform_events.c.request_id == project["request_id"],
                    platform_events.c.event_type == "request.progress",
                )
            )
            .scalars()
            .all()
        )
    assert session.status == "active"
    assert session.last_heartbeat_at == clock.now  # the heartbeat time, not the claim time
    queue.sweep_all()  # the database is shared, so the sweep's total counts other tests' sessions too
    with app_engine.connect() as conn:
        swept = conn.execute(
            select(agent_sessions.c.status)
            .join(leases, leases.c.agent_session_id == agent_sessions.c.id)
            .where(leases.c.request_id == project["request_id"])
        ).scalar_one()
    assert swept == "active"
    assert len(progress) == 1 and progress[0]["message"] == "Editing subnet.tf"
    assert len(json.dumps(progress[0])) < 2048


def test_t_e7_02_no_heartbeat_marks_the_session_lost_and_the_expired_lease_returns_the_request_to_pending(
    app_engine: Engine, tmp_path: Path
) -> None:
    """T-E7-02: after the heartbeat timeout with no heartbeat, the session is lost. The claim is kept until its lease
    expires; then the lease closes, the request is Pending again and its job is queued."""
    clock = Clock()
    project, mcp, queue, _ = _setup(app_engine, tmp_path, clock)
    call_tool(mcp, "claim_request", request_id=project["code"], holder="cursor-owner")

    clock.advance(timedelta(minutes=3))  # past the 120 second heartbeat timeout, before the 15 minute lease ends
    queue.sweep_all()
    with app_engine.connect() as conn:
        session_status = conn.execute(
            select(agent_sessions.c.status)
            .join(leases, leases.c.agent_session_id == agent_sessions.c.id)
            .where(leases.c.request_id == project["request_id"])
        ).scalar_one()
        state_while_held = conn.execute(
            select(requests.c.state).where(requests.c.id == project["request_id"])
        ).scalar_one()
    assert session_status == "lost"
    assert state_while_held == "Claimed"

    clock.advance(timedelta(minutes=13))  # 16 minutes after the claim: the lease has ended
    queue.sweep_all()
    with app_engine.connect() as conn:
        lease_open = conn.execute(
            select(leases.c.id).where(leases.c.request_id == project["request_id"], leases.c.released_at.is_(None))
        ).first()
        state = conn.execute(select(requests.c.state).where(requests.c.id == project["request_id"])).scalar_one()
        job_status = conn.execute(select(jobs.c.status).where(jobs.c.request_id == project["request_id"])).scalar_one()
    assert lease_open is None
    assert state == "Pending"
    assert job_status == "queued"


def test_e8_1_and_t_e8_01_submitted_diff_has_a_revision_row_and_a_file(app_engine: Engine, tmp_path: Path) -> None:
    """E8-1 and T-E8-01: the submit writes code_revisions sequence 1 with the changed files and the SHA-256 of the
    patch, and the patch file under work/_diffs/."""
    clock = Clock()
    project, mcp, _, work = _setup(app_engine, tmp_path, clock)
    call_tool(mcp, "claim_request", request_id=project["code"], holder="cursor-owner")
    (work / project["code"] / "subnet.tf").write_text(f"# change {uid()}\n", encoding="utf-8")

    call_tool(mcp, "submit_code_diff", request_id=project["code"])

    patch_file = work / "_diffs" / f"{project['code']}.patch"
    patch = patch_file.read_text(encoding="utf-8")
    with app_engine.connect() as conn:
        revision = conn.execute(
            select(code_revisions).where(code_revisions.c.request_id == project["request_id"])
        ).one()
    assert revision.sequence == 1
    assert list(revision.changed_files) == ["subnet.tf"]
    assert revision.diff_path == f"_diffs/{project['code']}.patch"
    assert revision.diff_sha256 == hashlib.sha256(patch.encode("utf-8")).hexdigest()


def test_e8_2_and_t_e8_02_the_diff_event_is_in_the_snapshot_the_live_stream_reads(
    app_engine: Engine, tmp_path: Path
) -> None:
    """E8-2 and T-E8-02: after the submit, the request.diff_submitted event is in the snapshot read after the last
    event seen before the submit. The live stream reads the same snapshot."""
    clock = Clock()
    project, mcp, _, work = _setup(app_engine, tmp_path, clock)
    call_tool(mcp, "claim_request", request_id=project["code"], holder="cursor-owner")
    with app_engine.connect() as conn:
        seen_before = conn.execute(
            select(func.coalesce(func.max(platform_events.c.id), 0)).where(
                platform_events.c.project_id == project["id"]
            )
        ).scalar_one()
    (work / project["code"] / "subnet.tf").write_text("# live update\n", encoding="utf-8")

    call_tool(mcp, "submit_code_diff", request_id=project["code"])

    snapshot = fetch_events_snapshot(app_engine, admin_context(app_engine, project["id"]), int(seen_before))
    assert snapshot.allowed is True
    new_events = [event for event, _keys in snapshot.events]
    diff_events = [event for event in new_events if event["type"] == "request.diff_submitted"]
    assert len(diff_events) == 1
    assert diff_events[0]["request_id"] == project["code"]
    assert diff_events[0]["payload"] == {"sequence": 1, "files": 1}


def test_t_e8_03_the_patch_text_is_absent_from_platform_events_and_audit_events(
    app_engine: Engine, tmp_path: Path
) -> None:
    """T-E8-03: the changed text is in the patch file only. It does not appear in any platform event or audit row of
    the project."""
    clock = Clock()
    project, mcp, _, work = _setup(app_engine, tmp_path, clock)
    call_tool(mcp, "claim_request", request_id=project["code"], holder="cursor-owner")
    marker = f"e8-03-marker-{uid()}"
    (work / project["code"] / "subnet.tf").write_text(f"# {marker}\n", encoding="utf-8")

    call_tool(mcp, "submit_code_diff", request_id=project["code"])

    assert marker in (work / "_diffs" / f"{project['code']}.patch").read_text(encoding="utf-8")
    with app_engine.connect() as conn:
        events = conn.execute(
            select(platform_events.c.payload).where(platform_events.c.project_id == project["id"])
        ).all()
        audits = conn.execute(select(audit_events.c.detail).where(audit_events.c.project_id == project["id"])).all()
    assert events and audits
    assert marker not in json.dumps([row.payload for row in events], default=str)
    assert marker not in json.dumps([row.detail for row in audits], default=str)
