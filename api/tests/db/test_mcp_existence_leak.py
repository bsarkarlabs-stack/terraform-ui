"""M4 rule for MCP request and project identifiers on real PostgreSQL 16, through the MCP tool interface.

An unknown request, a request whose target is disabled (inactive), a request whose target is restricted (hidden from
agents), and an archived project all give the same refusal (NOT_IN_SCOPE) and the same access.denied audit row. A
visible request is answered as before (covered by test_mcp_db.py).

One test per tool. Each one is parametrised over hidden, unknown and inactive, and a held lease is used on purpose: a
lease on a request that has become hidden must not change the answer.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from sqlalchemy import Engine, insert, select, update

from app.db.schema import audit_events, projects, target_memberships, targets
from app.mcp_server import build_mcp
from app.services.activity import ActivityLog
from app.services.request_queue import NOT_IN_SCOPE, RequestQueue
from tests.db.helpers import uid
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

# A lease token that is not the held one. It is a test value, not a credential.
WRONG_LEASE_TOKEN = "wrong-lease-token-for-tests"  # noqa: S105
CASES = ["hidden", "unknown", "inactive"]


@pytest.fixture
def source(tmp_path: Path) -> Path:
    return make_source_repo(tmp_path)


def _mcp(app_engine: Engine, tmp_path: Path, source: Path, slugs: list[str], clock: Clock) -> FastMCP:
    queue: RequestQueue = queue_for(app_engine, tmp_path / "work", source, frozenset(slugs), clock)
    return build_mcp(queue, ActivityLog(tmp_path / "work"), app_engine)


def _cursor_args(project_slug: str, target_key: str, key: str) -> dict[str, Any]:
    return {
        "project_slug": project_slug,
        "holder": "cursor-owner",
        "target_key": target_key,
        "operation": "create",
        "resource_type": "aws_subnet",
        "summary": "Created from Cursor",
        "configuration": dict(GOOD_CONFIG),
        "idempotency_key": key,
    }


def _set_target_status(engine: Engine, project: dict[str, Any], key: str, status: str) -> None:
    with engine.begin() as conn:
        conn.execute(
            update(targets).where(targets.c.project_id == project["id"], targets.c.key == key).values(status=status)
        )


def _restrict(engine: Engine, project: dict[str, Any], target: dict[str, Any], user: dict[str, Any]) -> None:
    """Restrict a target after a request already exists on it: the target is then hidden from agents."""
    with engine.begin() as conn:
        conn.execute(
            insert(target_memberships).values(
                project_id=project["id"], target_id=target["id"], user_id=user["id"], role="requester"
            )
        )


def _held_request(
    app_engine: Engine, tmp_path: Path, source: Path, case: str, claimed: bool
) -> tuple[FastMCP, str, str]:
    """A request made on a visible target, then made hidden, inactive or left unknown. Returns (mcp, code, token).

    With claimed=True the request is claimed first, so the agent holds a live lease when the target changes."""
    project = make_project(app_engine)
    user = make_user(app_engine, project, "requester")
    target = make_target(app_engine, project)
    clock = Clock()
    mcp = _mcp(app_engine, tmp_path, source, [project["slug"]], clock)
    created = call_tool(
        mcp, "create_request_from_cursor", **_cursor_args(project["slug"], target["key"], f"m4-{uid()}-key")
    )
    token = ""
    if claimed:
        token = call_tool(mcp, "claim_request", request_id=created["code"], holder="cursor-owner")["lease_token"]
    if case == "hidden":
        _restrict(app_engine, project, target, user)
    elif case == "inactive":
        _set_target_status(app_engine, project, target["key"], "disabled")
    code = created["code"] if case != "unknown" else f"REQ-unknown-{uid()}"
    return mcp, code, token


def _denied_request_ids(engine: Engine) -> set[str]:
    with engine.connect() as conn:
        rows = conn.execute(
            select(audit_events.c.target_id).where(
                audit_events.c.action == "access.denied", audit_events.c.target_type == "request"
            )
        ).all()
    return {str(row.target_id) for row in rows}


def _refusal_text(error: ToolError) -> str:
    return str(error).split(": ", 1)[1]


def _assert_one_refusal(engine: Engine, refused: ToolError, code: str, case: str) -> None:
    assert _refusal_text(refused) == NOT_IN_SCOPE, case
    assert code in _denied_request_ids(engine), case  # the refusal is kept, though the call failed


@pytest.mark.parametrize("case", CASES)
def test_m4_claim_request_hidden_unknown_and_inactive_get_one_answer(
    app_engine: Engine, tmp_path: Path, source: Path, case: str
) -> None:
    # A pending request whose target is hidden, inactive or gone must not be claimable.
    mcp, code, _ = _held_request(app_engine, tmp_path, source, case, claimed=False)
    with pytest.raises(ToolError) as refused:
        call_tool(mcp, "claim_request", request_id=code, holder="cursor-owner")
    _assert_one_refusal(app_engine, refused.value, code, case)


@pytest.mark.parametrize("case", CASES)
def test_m4_get_request_configuration_hidden_unknown_and_inactive_get_one_answer(
    app_engine: Engine, tmp_path: Path, source: Path, case: str
) -> None:
    mcp, code, token = _held_request(app_engine, tmp_path, source, case, claimed=True)
    with pytest.raises(ToolError) as refused:
        call_tool(mcp, "get_request_configuration", request_id=code, lease_token=token)
    _assert_one_refusal(app_engine, refused.value, code, case)


@pytest.mark.parametrize("case", CASES)
def test_m4_heartbeat_hidden_unknown_and_inactive_get_one_answer(
    app_engine: Engine, tmp_path: Path, source: Path, case: str
) -> None:
    mcp, code, token = _held_request(app_engine, tmp_path, source, case, claimed=True)
    # The held token and a wrong one: a wrong token must not reveal that the request exists ("does not match").
    for lease_token in (token, WRONG_LEASE_TOKEN):
        with pytest.raises(ToolError) as refused:
            call_tool(mcp, "heartbeat", request_id=code, lease_token=lease_token)
        _assert_one_refusal(app_engine, refused.value, code, case)


@pytest.mark.parametrize("case", CASES)
def test_m4_report_progress_hidden_unknown_and_inactive_get_one_answer(
    app_engine: Engine, tmp_path: Path, source: Path, case: str
) -> None:
    mcp, code, token = _held_request(app_engine, tmp_path, source, case, claimed=True)
    with pytest.raises(ToolError) as refused:
        call_tool(mcp, "report_progress", request_id=code, lease_token=token, message="Editing subnet.tf")
    _assert_one_refusal(app_engine, refused.value, code, case)


@pytest.mark.parametrize("case", CASES)
def test_m4_update_request_status_hidden_unknown_and_inactive_get_one_answer(
    app_engine: Engine, tmp_path: Path, source: Path, case: str
) -> None:
    mcp, code, token = _held_request(app_engine, tmp_path, source, case, claimed=True)
    with pytest.raises(ToolError) as refused:
        call_tool(mcp, "update_request_status", request_id=code, lease_token=token, target_state="Failed")
    _assert_one_refusal(app_engine, refused.value, code, case)


@pytest.mark.parametrize("case", CASES)
def test_m4_submit_code_diff_hidden_unknown_and_inactive_get_one_answer(
    app_engine: Engine, tmp_path: Path, source: Path, case: str
) -> None:
    mcp, code, token = _held_request(app_engine, tmp_path, source, case, claimed=True)
    with pytest.raises(ToolError) as refused:
        call_tool(mcp, "submit_code_diff", request_id=code, lease_token=token)
    _assert_one_refusal(app_engine, refused.value, code, case)


@pytest.mark.parametrize("case", CASES)
def test_m4_get_request_stack_directory_hidden_unknown_and_inactive_get_one_answer(
    app_engine: Engine, tmp_path: Path, source: Path, case: str
) -> None:
    mcp, code, token = _held_request(app_engine, tmp_path, source, case, claimed=True)
    with pytest.raises(ToolError) as refused:
        call_tool(mcp, "get_request_stack_directory", request_id=code, lease_token=token)
    _assert_one_refusal(app_engine, refused.value, code, case)


@pytest.mark.parametrize("case", CASES)
def test_m4_get_deployment_result_hidden_unknown_and_inactive_get_one_answer(
    app_engine: Engine, tmp_path: Path, source: Path, case: str
) -> None:
    # A visible request answers "not configured yet"; a hidden one must answer like an unknown one, not like that.
    mcp, code, _ = _held_request(app_engine, tmp_path, source, case, claimed=False)
    with pytest.raises(ToolError) as refused:
        call_tool(mcp, "get_deployment_result", request_id=code)
    _assert_one_refusal(app_engine, refused.value, code, case)


@pytest.mark.parametrize("case", ["archived", "unknown"])
def test_m4_register_agent_archived_and_unknown_projects_get_one_answer(
    app_engine: Engine, tmp_path: Path, source: Path, case: str
) -> None:
    project = make_project(app_engine)
    if case == "archived":
        slug = project["slug"]
        with app_engine.begin() as conn:
            conn.execute(update(projects).where(projects.c.id == project["id"]).values(status="archived"))
    else:
        slug = f"missing-{uid()}"
    mcp = _mcp(app_engine, tmp_path, source, [slug], Clock())

    # Without the status filter an archived project reached the enrollment check and got its own refusal text.
    with pytest.raises(ToolError) as refused:
        call_tool(mcp, "register_agent", project_slug=slug, agent_name="agent-m4", enrollment_code="not-a-real-code")
    assert _refusal_text(refused.value) == NOT_IN_SCOPE
