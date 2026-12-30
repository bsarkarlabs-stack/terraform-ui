"""B.5 and B.8 on real PostgreSQL 16, through the MCP tool interface (FastMCP call_tool), the way Cursor would call it.

Cursor's own connection is configured in Stage E. These tests call the same tools without a live Cursor.
Covered: Cursor-origin request creation, project scope, restricted targets for agents, the catalog and secret
rules, idempotency, heartbeat and progress with lease proof, stale tokens, the not-configured tools, and audit rows.
"""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from sqlalchemy import Engine, select

from app.auth.identity import Identity
from app.db.schema import audit_events, platform_events, requests
from app.mcp_server import NO_HELD_LEASE
from app.services.activity import ActivityLog
from app.services.request_queue import NOT_IN_SCOPE, RequestQueue
from app.services.requests_db import create_request, dashboard_actor
from tests.db.helpers import uid
from tests.db.stage_b_support import (
    GOOD_CONFIG,
    Clock,
    audit_actions,
    build_agent_mcp,
    call_tool,
    make_project,
    make_source_repo,
    make_target,
    make_user,
    queue_for,
)


@pytest.fixture
def source(tmp_path: Path) -> Path:
    return make_source_repo(tmp_path)


def _mcp(app_engine: Engine, tmp_path: Path, source: Path, slugs: list[str], clock: Clock) -> FastMCP:
    queue: RequestQueue = queue_for(app_engine, tmp_path / "work", source, frozenset(slugs), clock)
    return build_agent_mcp(queue, ActivityLog(tmp_path / "work"), app_engine)


def _create(mcp: FastMCP, project_slug: str, target_key: str, key: str, **overrides: Any) -> dict[str, Any]:
    args: dict[str, Any] = {
        "project_slug": project_slug,
        "holder": "cursor-owner",
        "target_key": target_key,
        "operation": "create",
        "resource_type": "aws_subnet",
        "summary": "Created from Cursor",
        "configuration": dict(GOOD_CONFIG),
        "idempotency_key": key,
    }
    args.update(overrides)
    result: dict[str, Any] = call_tool(mcp, "create_request_from_cursor", **args)
    return result


def _origin_of(engine: Engine, code: str) -> tuple[str, str | None]:
    """(origin, created_by_agent_id as text or None) of one request."""
    with engine.connect() as conn:
        row = conn.execute(
            select(requests.c.origin, requests.c.created_by_agent_id).where(requests.c.code == code)
        ).one()
    return row.origin, (str(row.created_by_agent_id) if row.created_by_agent_id else None)


def test_t_b5_01_cursor_origin_request_is_persistent_with_agent_actor_and_audit(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    mcp = _mcp(app_engine, tmp_path, source, [project["slug"]], Clock())

    created = _create(mcp, project["slug"], target["key"], "b501-cursor-key")
    assert created["origin"] == "cursor"
    assert created["state"] == "Pending"
    assert created["created"] is True
    origin, agent_id = _origin_of(app_engine, created["code"])
    assert origin == "cursor" and agent_id is not None
    assert audit_actions(app_engine, created["code"]) == ["request.create"]

    with app_engine.connect() as conn:
        actors = conn.execute(
            select(platform_events.c.actor_type, platform_events.c.actor_id).where(
                platform_events.c.event_type == "request.created",
                platform_events.c.request_id
                == select(requests.c.id).where(requests.c.code == created["code"]).scalar_subquery(),
            )
        ).all()
    assert [tuple(row) for row in actors] == [("agent", "cursor-owner")]


def test_t_b5_02_same_idempotency_key_replays_and_changed_input_is_refused(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    mcp = _mcp(app_engine, tmp_path, source, [project["slug"]], Clock())

    first = _create(mcp, project["slug"], target["key"], "b502-replay-key")
    again = _create(mcp, project["slug"], target["key"], "b502-replay-key")
    assert again["code"] == first["code"]
    assert again["created"] is False

    with pytest.raises(ToolError, match="different input"):
        _create(mcp, project["slug"], target["key"], "b502-replay-key", summary="A different summary")


def test_t_b5_03_out_of_scope_project_is_refused_and_the_refusal_is_audited(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    mine = make_project(app_engine)
    other = make_project(app_engine)
    target = make_target(app_engine, other)
    mcp = _mcp(app_engine, tmp_path, source, [mine["slug"]], Clock())
    actor = f"agent-{uid()}"

    with pytest.raises(ToolError, match="not in this agent's projects"):
        _create(mcp, other["slug"], target["key"], "b503-other-key", holder=actor)

    with app_engine.connect() as conn:
        reasons = conn.execute(
            select(audit_events.c.detail).where(
                audit_events.c.action == "mcp.refused", audit_events.c.actor_id == actor
            )
        ).all()
    assert [row.detail["reason"] for row in reasons] == ["scope"]


def test_t_b5_04_catalog_policy_and_secret_refusals_apply_to_cursor_too(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    mcp = _mcp(app_engine, tmp_path, source, [project["slug"]], Clock())

    with pytest.raises(ToolError, match="not available in the catalog"):
        _create(mcp, project["slug"], target["key"], "b504-iam-key", resource_type="aws_iam_role")
    with pytest.raises(ToolError, match="secret-looking"):
        _create(
            mcp,
            project["slug"],
            target["key"],
            "b504-secret-key",
            configuration={"vpc_id": "vpc-mock-01", "api_token": "x"},
        )


def test_t_b5_05_agents_cannot_create_on_restricted_targets_and_the_denial_is_kept(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    project = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    restricted = make_target(app_engine, project, restricted_to=[(admin, "requester")])
    mcp = _mcp(app_engine, tmp_path, source, [project["slug"]], Clock())

    # Master 17.6: a restricted target is concealed. It gets the same answer as an unknown one.
    with pytest.raises(ToolError) as hidden:
        _create(mcp, project["slug"], restricted["key"], "b505-restricted-key")
    with pytest.raises(ToolError) as unknown:
        _create(mcp, project["slug"], "no-such-target", "b505-unknown-key")
    assert str(hidden.value) == str(unknown.value)
    assert str(hidden.value).endswith(NOT_IN_SCOPE)
    with app_engine.connect() as conn:
        denied = conn.execute(
            select(audit_events.c.id).where(
                audit_events.c.action == "access.denied", audit_events.c.target_id == restricted["key"]
            )
        ).all()
    assert len(denied) == 1  # committed although the call was refused


def test_t_b5_06_project_context_lists_only_that_project_and_marks_restricted_targets(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    project = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    open_target = make_target(app_engine, project)
    restricted = make_target(app_engine, project, restricted_to=[(admin, "requester")])
    other = make_project(app_engine)
    other_target = make_target(app_engine, other)
    mcp = _mcp(app_engine, tmp_path, source, [project["slug"]], Clock())

    context = call_tool(mcp, "get_project_context", project_slug=project["slug"])
    flags = {item["key"]: item["restricted"] for item in context["targets"]}
    assert flags[open_target["key"]] is False
    assert flags[restricted["key"]] is True
    assert other_target["key"] not in flags
    assert "aws_subnet" in context["resource_types"]

    with pytest.raises(ToolError):
        call_tool(mcp, "get_project_context", project_slug=other["slug"])


def test_t_b5_07_heartbeat_and_progress_need_the_lease_and_never_extend_it(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    clock = Clock()
    mcp = _mcp(app_engine, tmp_path, source, [project["slug"]], clock)
    created = _create(mcp, project["slug"], target["key"], "b507-progress-key")

    claimed = call_tool(mcp, "claim_request", request_id=created["code"], holder="cursor-owner")

    clock.advance(timedelta(minutes=5))
    beat = call_tool(mcp, "heartbeat", request_id=created["code"])
    assert beat["state"] == "Claimed"
    assert beat["lease_expires_at"] == claimed["lease_expires_at"]  # a heartbeat never extends the lease

    progress = call_tool(mcp, "report_progress", request_id=created["code"], message="Editing subnet.tf", percent=40)
    assert progress["recorded"] is True
    with app_engine.connect() as conn:
        messages = conn.execute(
            select(platform_events.c.payload).where(platform_events.c.event_type == "request.progress")
        ).all()
    assert any(row.payload.get("message") == "Editing subnet.tf" for row in messages)

    with pytest.raises(ToolError, match="secret"):
        call_tool(
            mcp,
            "report_progress",
            request_id=created["code"],
            message="token " + "AKIA" + "ABCDEFGHIJKLMNOP" + " found",  # built at run time, not key-shaped in source
        )
    with pytest.raises(ToolError, match="characters"):
        call_tool(mcp, "report_progress", request_id=created["code"], message="x" * 201)


def test_t_b5_08_another_session_cannot_heartbeat_or_report(app_engine: Engine, tmp_path: Path, source: Path) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    mcp = _mcp(app_engine, tmp_path, source, [project["slug"]], Clock())
    created = _create(mcp, project["slug"], target["key"], "b508-token-key")
    call_tool(mcp, "claim_request", request_id=created["code"], holder="cursor-owner")

    with pytest.raises(ToolError, match=NO_HELD_LEASE):
        call_tool(mcp, "heartbeat", agent="other-agent", request_id=created["code"])
    with pytest.raises(ToolError, match=NO_HELD_LEASE):
        call_tool(mcp, "report_progress", agent="other-agent", request_id=created["code"], message="hello")


def test_t_b5_09_inventory_and_deployment_results_are_not_configured_yet(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    mcp = _mcp(app_engine, tmp_path, source, [project["slug"]], Clock())
    created = _create(mcp, project["slug"], target["key"], "b509-na-key")

    # D.9: get_aws_inventory is no longer a stub. It reads this target's inventory, which is empty here.
    assert call_tool(mcp, "get_aws_inventory", project_slug=project["slug"], target_key=target["key"]) == []
    with pytest.raises(ToolError, match="not configured"):
        call_tool(mcp, "get_deployment_result", request_id=created["code"])


def test_t_b8_05_dashboard_and_cursor_requests_are_both_audited(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    project = make_project(app_engine)
    user = make_user(app_engine, project, "requester")
    target = make_target(app_engine, project)
    identity = Identity(user_id=user["id"], login=user["login"])
    with app_engine.begin() as conn:
        _, dashboard_code, created = create_request(
            conn,
            project_id=project["id"],
            actor=dashboard_actor(identity),
            idempotency_key=f"dash-{uid()}-key",
            target_key=target["key"],
            operation="create",
            resource_type="aws_subnet",
            summary="From the dashboard",
            configuration=dict(GOOD_CONFIG),
        )
    assert created is True
    assert audit_actions(app_engine, dashboard_code) == ["request.create"]
    assert _origin_of(app_engine, dashboard_code) == ("dashboard", None)

    mcp = _mcp(app_engine, tmp_path, source, [project["slug"]], Clock())
    cursor = _create(mcp, project["slug"], target["key"], "b805-cursor-key", summary="From Cursor")
    assert audit_actions(app_engine, cursor["code"]) == ["request.create"]
    assert _origin_of(app_engine, cursor["code"])[0] == "cursor"
