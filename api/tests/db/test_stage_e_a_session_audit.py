"""Stage E, first half (E.1 and E.9) on real PostgreSQL 16: agent registration and its credential, the audit row of a
denied MCP call, the execution mode on the rows of one request, and the background executor that does not start.

- E1-1 and T-E1-03 are gaps today (xfail): register_agent returns no session credential, and the session row keeps no
  credential digest. The registration itself (agent, session, enrollment used) works and is checked below.
- E1-3: a denied MCP call writes an `mcp.refused` audit row with outcome denied and no token in it.
- E9-1 and T-E9-01: execution mode is recorded on jobs, sessions and request events; a background job the executor
  does not start stays queued with the reason NotConfigured.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from sqlalchemy import Engine, insert, select

from app.auth.identity import Identity
from app.db.schema import agent_sessions, audit_events, jobs, leases, request_events, requests
from app.mcp_server import build_mcp
from app.services.activity import ActivityLog
from app.services.agent_enrollment import create_enrollment
from app.services.background_executor import NOT_CONFIGURED, NotConfigured, StartOutcome, offer_queued_job
from app.services.requests_db import create_request, dashboard_actor
from tests.db.helpers import new_request, uid
from tests.db.stage_b_support import (
    GOOD_CONFIG,
    Clock,
    call_tool,
    make_project,
    make_source_repo,
    make_target,
    make_user,
    queue_for,
)


def _mcp(engine: Engine, tmp_path: Path, slugs: list[str]) -> FastMCP:
    source = make_source_repo(tmp_path)
    queue = queue_for(engine, tmp_path / "work", source, frozenset(slugs), Clock())
    return build_mcp(queue, ActivityLog(tmp_path / "work"), engine)


def _enrollment_code(engine: Engine, project: dict[str, Any], user: dict[str, Any]) -> str:
    with engine.begin() as conn:
        code = create_enrollment(
            conn, project_id=project["id"], user_id=user["id"], login=user["login"], now=datetime.now(UTC)
        )
    return code.code


@pytest.mark.xfail(strict=True, reason="E.1 not implemented")
def test_e1_1_register_agent_returns_a_session_credential_once(app_engine: Engine, tmp_path: Path) -> None:
    """E1-1 (gap): register_agent should return a session credential, shown once. Today the tool returns the
    session id, the agent name and the expiry only, so no credential can be used on the next call."""
    project = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    mcp = _mcp(app_engine, tmp_path, [project["slug"]])

    registered = call_tool(
        mcp,
        "register_agent",
        project_slug=project["slug"],
        agent_name=f"agent-{uid()}",
        enrollment_code=_enrollment_code(app_engine, project, admin),
    )

    assert isinstance(registered.get("credential"), str) and registered["credential"]


def test_e1_1_register_agent_opens_an_active_manual_ide_session_and_uses_the_code(
    app_engine: Engine, tmp_path: Path
) -> None:
    """E1-1 (what exists): registration creates an agent session in mode manual_ide with its expiry, and the
    enrollment code cannot be used a second time."""
    project = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    code = _enrollment_code(app_engine, project, admin)
    mcp = _mcp(app_engine, tmp_path, [project["slug"]])
    agent_name = f"agent-{uid()}"

    registered = call_tool(
        mcp, "register_agent", project_slug=project["slug"], agent_name=agent_name, enrollment_code=code
    )

    with app_engine.connect() as conn:
        row = conn.execute(
            select(agent_sessions.c.status, agent_sessions.c.execution_mode).where(
                agent_sessions.c.id == registered["session_id"]
            )
        ).one()
    assert (row.status, row.execution_mode) == ("active", "manual_ide")
    with pytest.raises(ToolError):
        call_tool(mcp, "register_agent", project_slug=project["slug"], agent_name=agent_name, enrollment_code=code)


@pytest.mark.xfail(strict=True, reason="E.1 not implemented")
def test_t_e1_03_the_session_credential_is_stored_only_as_a_sha256_digest(app_engine: Engine, tmp_path: Path) -> None:
    """T-E1-03 (gap): the session row should hold the SHA-256 digest of its credential (64 hex characters). Today the
    column stays empty, because the MCP registration does not create a credential at all."""
    project = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    mcp = _mcp(app_engine, tmp_path, [project["slug"]])
    registered = call_tool(
        mcp,
        "register_agent",
        project_slug=project["slug"],
        agent_name=f"agent-{uid()}",
        enrollment_code=_enrollment_code(app_engine, project, admin),
    )

    with app_engine.connect() as conn:
        digest = conn.execute(
            select(agent_sessions.c.credential_digest).where(agent_sessions.c.id == registered["session_id"])
        ).scalar_one()
    assert digest is not None and len(digest) == 64


def test_e1_3_a_denied_mcp_call_writes_a_refused_audit_row_without_a_token(app_engine: Engine, tmp_path: Path) -> None:
    """E1-3: a request of another project is refused with the same generic text. The audit row is kept with outcome
    denied, the tool name and a fixed reason. No lease token or credential is in the row."""
    mine = make_project(app_engine)
    theirs = make_project(app_engine)
    target = make_target(app_engine, theirs)
    user = make_user(app_engine, theirs, "requester")
    with app_engine.begin() as conn:
        _, code, _ = create_request(
            conn,
            project_id=theirs["id"],
            actor=dashboard_actor(Identity(user_id=user["id"], login=user["login"])),
            idempotency_key=f"e13-{uid()}",
            target_key=target["key"],
            operation="create",
            resource_type="aws_subnet",
            summary="Other project request",
            configuration=dict(GOOD_CONFIG),
        )
    mcp = _mcp(app_engine, tmp_path, [mine["slug"]])
    holder = f"agent-{uid()}"

    with pytest.raises(ToolError):
        call_tool(mcp, "claim_request", request_id=code, holder=holder)

    with app_engine.connect() as conn:
        rows = conn.execute(
            select(audit_events.c.outcome, audit_events.c.detail, audit_events.c.action).where(
                audit_events.c.action == "mcp.refused", audit_events.c.actor_id == holder
            )
        ).all()
    assert [(row.outcome, row.detail) for row in rows] == [("denied", {"reason": "scope"})]
    assert rows[0].action == "mcp.refused"


def test_e9_1_execution_mode_is_recorded_on_the_job_the_session_and_the_request_event(
    app_engine: Engine, tmp_path: Path
) -> None:
    """E9-1: a dashboard request records manual_ide on its job and on its creation event. The claim that follows
    records manual_ide on the agent session."""
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    user = make_user(app_engine, project, "requester")
    with app_engine.begin() as conn:
        request_id, code, _ = create_request(
            conn,
            project_id=project["id"],
            actor=dashboard_actor(Identity(user_id=user["id"], login=user["login"])),
            idempotency_key=f"e91-{uid()}",
            target_key=target["key"],
            operation="create",
            resource_type="aws_subnet",
            summary="Execution mode check",
            configuration=dict(GOOD_CONFIG),
        )
    mcp = _mcp(app_engine, tmp_path, [project["slug"]])
    claimed = call_tool(mcp, "claim_request", request_id=code, holder=f"agent-{uid()}")

    with app_engine.connect() as conn:
        job_modes = conn.execute(select(jobs.c.execution_mode).where(jobs.c.request_id == request_id)).scalars().all()
        event_modes = (
            conn.execute(select(request_events.c.execution_mode).where(request_events.c.request_id == request_id))
            .scalars()
            .all()
        )
        session_mode = conn.execute(
            select(agent_sessions.c.execution_mode)
            .join(leases, leases.c.agent_session_id == agent_sessions.c.id)
            .where(leases.c.request_id == request_id)
        ).scalar_one()
    assert set(job_modes) == {"manual_ide"}
    assert set(event_modes) == {"manual_ide"}
    assert session_mode == "manual_ide"
    assert claimed["state"] == "Claimed"


def test_t_e9_01_background_request_stays_queued_with_the_reason_not_configured(app_engine: Engine) -> None:
    """T-E9-01: a background job is offered to the executor. NotConfigured starts nothing, the job stays queued, the
    request keeps its state, and the reason NotConfigured is written to request_events."""
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    user = make_user(app_engine, project, "requester")
    with app_engine.begin() as conn:
        request_id = new_request(
            conn,
            project["id"],
            target["id"],
            origin="dashboard",
            user_id=user["id"],
            execution_mode="background_agent",
        )
        conn.execute(
            insert(jobs).values(
                project_id=project["id"], request_id=request_id, execution_mode="background_agent", status="queued"
            )
        )

    with app_engine.begin() as conn:
        outcome = offer_queued_job(conn, project["id"], request_id, NotConfigured())

    assert outcome == StartOutcome(started=False, reason=NOT_CONFIGURED)
    with app_engine.connect() as conn:
        job_status = conn.execute(select(jobs.c.status).where(jobs.c.request_id == request_id)).scalar_one()
        state = conn.execute(select(requests.c.state).where(requests.c.id == request_id)).scalar_one()
        reasons = conn.execute(
            select(request_events.c.reason, request_events.c.execution_mode).where(
                request_events.c.request_id == request_id
            )
        ).all()
    assert (job_status, state) == ("queued", "Pending")
    assert [tuple(row) for row in reasons] == [("NotConfigured", "background_agent")]


def test_t_e9_01_a_manual_job_is_never_offered_to_the_background_executor(app_engine: Engine) -> None:
    """T-E9-01 (negative): only a queued background job is offered. A manual IDE job gets no outcome and no event."""
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    user = make_user(app_engine, project, "requester")
    with app_engine.begin() as conn:
        request_id = new_request(conn, project["id"], target["id"], origin="dashboard", user_id=user["id"])
        conn.execute(
            insert(jobs).values(
                project_id=project["id"], request_id=request_id, execution_mode="manual_ide", status="queued"
            )
        )

    with app_engine.begin() as conn:
        assert offer_queued_job(conn, project["id"], request_id, NotConfigured()) is None
    with app_engine.connect() as conn:
        assert conn.execute(select(request_events.c.id).where(request_events.c.request_id == request_id)).all() == []
