"""E.9-3 on real PostgreSQL 16: background mode waits with the reason NotConfigured; manual mode runs the E2 flow.

T-E9-02 drives the flow through the MCP tool interface (FastMCP call_tool), as tests/db/test_mcp_db.py does. It is the
simulated client, not Cursor, so it carries the `simulated` marker.
"""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, insert, select

from app.db.schema import jobs, request_events, requests
from app.mcp_server import build_mcp
from app.services.activity import ActivityLog
from app.services.background_executor import NotConfigured, StartOutcome, offer_queued_job
from app.services.request_queue import RequestQueue
from app.services.workspace import Workspaces
from app.store.postgres_requests import PostgresRequestStore
from tests.db.helpers import new_project, new_request, new_target, new_user, uid
from tests.db.stage_b_support import (
    BASE_TF,
    GOOD_CONFIG,
    TTL,
    Clock,
    call_tool,
    make_project,
    make_source_repo,
    make_target,
)

STACK = "stack"


def test_t_e9_01_background_request_stays_queued_with_reason_not_configured(app_engine: Engine) -> None:
    with app_engine.begin() as conn:
        project_id = new_project(conn)
        target_id = new_target(conn, project_id)
        request_id = new_request(conn, project_id, target_id, user_id=new_user(conn), execution_mode="background_agent")
        conn.execute(
            insert(jobs).values(
                project_id=project_id, request_id=request_id, execution_mode="background_agent", status="queued"
            )
        )

    with app_engine.begin() as conn:
        outcome = offer_queued_job(conn, project_id, request_id, NotConfigured())

    assert outcome == StartOutcome(started=False, reason="NotConfigured")
    with app_engine.connect() as conn:
        job_status = conn.execute(select(jobs.c.status).where(jobs.c.request_id == request_id)).scalar_one()
        state = conn.execute(select(requests.c.state).where(requests.c.id == request_id)).scalar_one()
        events = conn.execute(
            select(request_events.c.reason, request_events.c.execution_mode, request_events.c.to_state).where(
                request_events.c.request_id == request_id
            )
        ).all()
    assert job_status == "queued"
    assert state == "Pending"
    assert [(row.reason, row.execution_mode, row.to_state) for row in events] == [
        ("NotConfigured", "background_agent", "Pending")
    ]


@pytest.mark.simulated
def test_t_e9_02_manual_request_is_not_offered_and_runs_the_e2_flow(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    clock = Clock()
    work = tmp_path / "work"
    queue = RequestQueue(
        store=PostgresRequestStore(app_engine, clock=clock),
        workspaces=Workspaces(work, str(make_source_repo(tmp_path))),
        allowed_projects=frozenset({project["slug"]}),
        lease_ttl=TTL,
        clock=clock,
        stack_dir=STACK,
    )
    mcp = build_mcp(queue, ActivityLog(work), app_engine)
    created: dict[str, Any] = call_tool(
        mcp,
        "create_request_from_cursor",
        project_slug=project["slug"],
        holder="cursor-owner",
        target_key=target["key"],
        operation="create",
        resource_type="aws_subnet",
        summary="Manual mode request",
        configuration=dict(GOOD_CONFIG),
        idempotency_key=f"e9-{uid()}",
    )
    code = created["code"]
    with app_engine.connect() as conn:
        request_id = conn.execute(select(requests.c.id).where(requests.c.code == code)).scalar_one()

    # Manual IDE jobs are never offered to a background executor.
    with app_engine.begin() as conn:
        assert offer_queued_job(conn, project["id"], uuid.UUID(str(request_id)), NotConfigured()) is None

    claimed = call_tool(mcp, "claim_request", request_id=code, holder="cursor-owner")
    token = claimed["lease_token"]
    configuration = call_tool(mcp, "get_request_configuration", request_id=code, lease_token=token)
    assert configuration["configuration"]["cidr_block"] == GOOD_CONFIG["cidr_block"]

    (work / claimed["workspace"] / STACK / "main.tf").write_text(
        BASE_TF.replace("10.10.3.0/24", "10.10.4.0/24"), encoding="utf-8"
    )
    submitted = call_tool(mcp, "submit_code_diff", request_id=code, lease_token=token)
    assert submitted["state"] == "CodeReady"
    assert submitted["changed_files"] == [f"{STACK}/main.tf"]

    with app_engine.connect() as conn:
        reasons = conn.execute(
            select(request_events.c.reason).where(
                request_events.c.request_id == request_id, request_events.c.reason == "NotConfigured"
            )
        ).all()
    assert reasons == []  # nothing was recorded as not configured for a manual request
