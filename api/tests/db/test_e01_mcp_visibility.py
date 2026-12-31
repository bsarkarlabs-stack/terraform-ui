"""E01 on real PostgreSQL 16 through the MCP tool interface: an agent session sees only the requests it may use.

Master 17.6 and the M4 rule: a restricted target is hidden from agents. A request on that target must not appear in
list_pending_requests, and a claim on it gets the same refusal as an unknown request id. A dashboard-origin request
on a restricted target is created by a member of that target, so the dashboard still shows it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from mcp.server.fastmcp.exceptions import ToolError
from sqlalchemy import Engine

from app.services.activity import ActivityLog
from app.services.request_queue import NOT_IN_SCOPE
from app.services.requests_db import Actor, create_request
from tests.db.helpers import uid
from tests.db.stage_b_support import (
    GOOD_CONFIG,
    Clock,
    build_agent_mcp,
    call_tool,
    git,
    make_project,
    make_source_repo,
    make_target,
    make_user,
    queue_for,
)


def _cursor_request(mcp: Any, project_slug: str, target_key: str) -> str:
    created: dict[str, Any] = call_tool(
        mcp,
        "create_request_from_cursor",
        project_slug=project_slug,
        holder="cursor-owner",
        target_key=target_key,
        operation="create",
        resource_type="aws_subnet",
        summary="E01 visibility",
        configuration=dict(GOOD_CONFIG),
        idempotency_key=f"e01-{uid()}-key",
    )
    return str(created["code"])


def _dashboard_request(engine: Engine, project: dict[str, Any], user: dict[str, Any], target_key: str) -> str:
    actor = Actor(origin="dashboard", actor_type="user", actor_id=user["login"], user_id=user["id"])
    with engine.begin() as conn:
        _, code, _ = create_request(
            conn,
            project_id=project["id"],
            actor=actor,
            idempotency_key=f"e01-dash-{uid()}-key",
            target_key=target_key,
            operation="create",
            resource_type="aws_subnet",
            summary="E01 dashboard, restricted",
            configuration=dict(GOOD_CONFIG),
        )
    return str(code)


def test_e01_pending_list_hides_requests_on_restricted_targets(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    open_target = make_target(app_engine, project)
    restricted = make_target(app_engine, project, restricted_to=[(admin, "requester")])
    clock = Clock()
    queue = queue_for(app_engine, tmp_path / "work", make_source_repo(tmp_path), frozenset({project["slug"]}), clock)
    mcp = build_agent_mcp(queue, ActivityLog(tmp_path / "work"), app_engine)

    open_code = _cursor_request(mcp, project["slug"], open_target["key"])  # also opens the agent session
    hidden_code = _dashboard_request(app_engine, project, admin, restricted["key"])

    listed = {item["request_id"] for item in call_tool(mcp, "list_pending_requests")}
    assert open_code in listed
    assert hidden_code not in listed

    # The claim refusal is the same as for an unknown id (M4): no information about the hidden request.
    with pytest.raises(ToolError) as hidden:
        call_tool(mcp, "claim_request", request_id=hidden_code, holder="cursor-owner")
    assert str(hidden.value).endswith(NOT_IN_SCOPE)


def test_e02_submit_leaves_the_source_repository_unchanged(app_engine: Engine, tmp_path: Path) -> None:
    """Hard case: the change lives only in the claimed workspace. Submit never commits to the source repository."""
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    source = make_source_repo(tmp_path)
    clock = Clock()
    queue = queue_for(app_engine, tmp_path / "work", source, frozenset({project["slug"]}), clock)
    mcp = build_agent_mcp(queue, ActivityLog(tmp_path / "work"), app_engine)
    code = _cursor_request(mcp, project["slug"], target["key"])
    head_before = git(source, "rev-parse", "HEAD").strip()

    claimed = call_tool(mcp, "claim_request", request_id=code, holder="cursor-owner")
    assert claimed["base_revision"] == head_before

    # Bounded errors: a 201-character progress line is refused with the limit, and the claim is kept.
    with pytest.raises(ToolError, match="1 to 200"):
        call_tool(mcp, "report_progress", request_id=code, message="x" * 201)

    workspace_file = tmp_path / "work" / code / "stack" / "main.tf"
    workspace_file.write_bytes(workspace_file.read_bytes() + b"# simulated agent edit\n")
    submitted = call_tool(mcp, "submit_code_diff", request_id=code)
    assert submitted["changed_files"] == ["stack/main.tf"]
    assert submitted["state"] == "CodeReady"

    assert git(source, "rev-parse", "HEAD").strip() == head_before  # no commit on submit
    assert git(source, "status", "--porcelain") == ""  # no edit reached the source repository
    assert "simulated agent edit" not in (source / "stack" / "main.tf").read_text(encoding="utf-8")
