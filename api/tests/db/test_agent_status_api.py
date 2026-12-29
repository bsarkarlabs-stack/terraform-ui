"""Stage E API fields on GET /agents (web Busy and Failed states), on real PostgreSQL 16.

busy and active_request_code come from the agent's active lease (released_at IS NULL). last_attempt_failed is true when
the agent's most recent job attempt ends on a failed job (the store records a failed request on its job, not on the
attempt). No lease token or credential is returned.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from sqlalchemy import Engine

from app.mcp_server import build_mcp
from app.services import agent_sessions as sessions
from app.services.activity import ActivityLog
from tests.db.stage_b_support import Clock, call_tool, make_source_repo, queue_for
from tests.db.test_requests_api import GOOD_BODY, _client, _project

AGENT = "agent-status"


def _agent(engine: Engine, tmp_path: Path, project: dict[str, Any]) -> tuple[Any, Clock]:
    clock = Clock()
    queue = queue_for(engine, tmp_path / "work", make_source_repo(tmp_path), frozenset({project["slug"]}), clock)
    return build_mcp(queue, ActivityLog(tmp_path / "work"), engine, clock=clock), clock


def _agent_row(engine: Engine, tmp_path: Path, project: dict[str, Any]) -> dict[str, Any]:
    with _client(tmp_path, engine, project["login"]) as client:
        rows = client.get(f"/api/v1/projects/{project['slug']}/agents").json()
    matching = [row for row in rows if row["name"] == AGENT]
    assert matching, rows
    return dict(matching[0])


def test_busy_and_last_attempt_failed_follow_the_lease_and_the_job(tmp_path: Path, app_engine: Engine) -> None:
    project = _project(app_engine, "requester")
    mcp, clock = _agent(app_engine, tmp_path, project)
    with app_engine.begin() as conn:
        code, _ = sessions.create_enrollment_code(conn, project["project_id"], None, clock())
    call_tool(mcp, "register_agent", project_slug=project["slug"], enrollment_code=code, agent_name=AGENT)
    created = call_tool(
        mcp,
        "create_request_from_cursor",
        project_slug=project["slug"],
        holder="cursor-owner",
        target_key=GOOD_BODY["target_key"],
        operation="create",
        resource_type="aws_subnet",
        summary="Stage E status test",
        configuration=dict(GOOD_BODY["configuration"]),
        idempotency_key="estatus-create-key",
    )
    claimed = call_tool(mcp, "claim_request", request_id=created["code"], holder=AGENT)

    busy = _agent_row(app_engine, tmp_path, project)
    assert busy["busy"] is True
    assert busy["active_request_code"] == created["code"]
    assert busy["last_attempt_failed"] is False
    assert "lease_token" not in busy and "session_credential" not in busy

    call_tool(
        mcp,
        "update_request_status",
        request_id=created["code"],
        lease_token=claimed["lease_token"],
        target_state="Failed",
    )
    done = _agent_row(app_engine, tmp_path, project)
    assert done["busy"] is False
    assert done["active_request_code"] is None
    assert done["last_attempt_failed"] is True


def test_progress_is_newest_first_capped_at_twenty_and_never_shows_the_token(
    tmp_path: Path, app_engine: Engine
) -> None:
    project = _project(app_engine, "requester")
    mcp, clock = _agent(app_engine, tmp_path, project)
    with app_engine.begin() as conn:
        code, _ = sessions.create_enrollment_code(conn, project["project_id"], None, clock())
    call_tool(mcp, "register_agent", project_slug=project["slug"], enrollment_code=code, agent_name=AGENT)
    created = call_tool(
        mcp,
        "create_request_from_cursor",
        project_slug=project["slug"],
        holder="cursor-owner",
        target_key=GOOD_BODY["target_key"],
        operation="create",
        resource_type="aws_subnet",
        summary="Stage E progress test",
        configuration=dict(GOOD_BODY["configuration"]),
        idempotency_key="eprogress-create-key",
    )
    claimed = call_tool(mcp, "claim_request", request_id=created["code"], holder=AGENT)
    for index in range(21):
        call_tool(
            mcp,
            "report_progress",
            request_id=created["code"],
            lease_token=claimed["lease_token"],
            message=f"step {index}",
            percent=index * 4,
        )

    with _client(tmp_path, app_engine, project["login"]) as client:
        response = client.get(f"/api/v1/projects/{project['slug']}/requests/{created['code']}")
    assert response.status_code == 200, response.text
    body = response.json()
    assert len(body["progress"]) == 20
    assert body["progress"][0]["message"] == "step 20"  # newest first; the first report is dropped by the cap
    assert body["progress"][-1]["message"] == "step 1"
    assert body["progress"][0]["percent"] == 80
    assert body["progress"][0]["actor"] == AGENT
    assert claimed["lease_token"] not in response.text
