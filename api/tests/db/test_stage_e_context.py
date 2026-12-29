"""E.4 on real PostgreSQL 16, through the MCP tool interface: get_project_stack_context and get_request_stack_directory.

T-E4-01: the context contains only the caller's project; another project, a restricted target and an inactive stack
never appear, and an out-of-scope project is refused with the same message as an unknown one.
T-E4-02: the response has no state or secret-looking value (secret_rules_in) and no key named state or account_id,
even when the rows hold a state key reference and a credential reference.

No AWS and no Git call: the rows are written with the Core tables, and the claim uses the local source fixture.
"""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

import pytest
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from sqlalchemy import Engine, insert, update

from app.db.schema import repository_connections, requests, stacks
from app.domain.secret_check import secret_rules_in
from app.mcp_server import build_mcp
from app.services.activity import ActivityLog
from app.services.request_queue import NOT_IN_SCOPE, RequestQueue
from tests.db.helpers import uid
from tests.db.stage_b_support import (
    Clock,
    call_tool,
    make_project,
    make_source_repo,
    make_target,
    make_user,
    queue_for,
)

REPOSITORY = "example-org/terraform-stacks"
GOOD_CONFIG = {"vpc_id": "vpc-mock-01", "cidr_block": "10.10.3.0/24", "availability_zone": "mock-az-a"}


@pytest.fixture
def source(tmp_path: Path) -> Path:
    return make_source_repo(tmp_path)


def _mcp(app_engine: Engine, tmp_path: Path, source: Path, slugs: list[str], clock: Clock) -> FastMCP:
    queue: RequestQueue = queue_for(app_engine, tmp_path / "work", source, frozenset(slugs), clock)
    return build_mcp(queue, ActivityLog(tmp_path / "work"), app_engine)


def _stack(
    engine: Engine,
    project: dict[str, Any],
    target: dict[str, Any],
    source_dir: str,
    *,
    repo_status: str = "active",
    stack_status: str = "active",
    state_key_ref: str | None = None,
    credential_ref: str | None = None,
) -> uuid.UUID:
    with engine.begin() as conn:
        connection_id = conn.execute(
            insert(repository_connections)
            .values(
                project_id=project["id"],
                label=f"repo-{uid()}",
                repo_ref=REPOSITORY,
                default_branch="release",
                credential_ref=credential_ref,
                status=repo_status,
            )
            .returning(repository_connections.c.id)
        ).scalar_one()
        return conn.execute(
            insert(stacks)
            .values(
                project_id=project["id"],
                target_id=target["id"],
                source_dir=source_dir,
                repository_connection_id=connection_id,
                state_key_ref=state_key_ref,
                status=stack_status,
            )
            .returning(stacks.c.id)
        ).scalar_one()


def _claimed_request(mcp: FastMCP, project: dict[str, Any], target: dict[str, Any], key: str) -> dict[str, Any]:
    created = call_tool(
        mcp,
        "create_request_from_cursor",
        project_slug=project["slug"],
        holder="cursor-owner",
        target_key=target["key"],
        operation="create",
        resource_type="aws_subnet",
        summary="Context test",
        configuration=dict(GOOD_CONFIG),
        idempotency_key=key,
    )
    claimed = call_tool(mcp, "claim_request", request_id=created["code"], holder="cursor-owner")
    return {"code": created["code"], "token": claimed["lease_token"]}


def _keys(value: Any) -> set[str]:
    """Every dictionary key in a nested response."""
    found: set[str] = set()
    if isinstance(value, dict):
        for key, item in value.items():
            found.add(str(key))
            found |= _keys(item)
    elif isinstance(value, list):
        for item in value:
            found |= _keys(item)
    return found


def test_T_E4_01_context_contains_only_the_callers_project(app_engine: Engine, tmp_path: Path, source: Path) -> None:
    mine = make_project(app_engine)
    theirs = make_project(app_engine)
    my_target = make_target(app_engine, mine)
    foreign_target = make_target(app_engine, theirs)
    _stack(app_engine, mine, my_target, "network")
    _stack(app_engine, theirs, foreign_target, "foreign-stack")
    _stack(app_engine, mine, my_target, "retired", stack_status="disabled")
    user = make_user(app_engine, mine, "requester")
    restricted = make_target(app_engine, mine, restricted_to=[(user, "requester")])
    _stack(app_engine, mine, restricted, "restricted-stack")
    mcp = _mcp(app_engine, tmp_path, source, [mine["slug"]], Clock())

    context = call_tool(mcp, "get_project_stack_context", project_slug=mine["slug"])

    assert context["project"] == mine["slug"]
    assert [target["key"] for target in context["targets"]] == [my_target["key"]]
    stack_dirs = [stack["source_dir"] for stack in context["targets"][0]["stacks"]]
    assert stack_dirs == ["network"]  # the disabled stack and the foreign and restricted ones are absent
    assert context["targets"][0]["stacks"][0]["branch"] == "release"
    assert context["targets"][0]["stacks"][0]["repository_ref"] == REPOSITORY
    dumped = repr(context)
    assert theirs["slug"] not in dumped and foreign_target["key"] not in dumped
    assert restricted["key"] not in dumped and "restricted-stack" not in dumped

    with pytest.raises(ToolError) as refused:
        call_tool(mcp, "get_project_stack_context", project_slug=theirs["slug"])
    assert str(refused.value).split(": ", 1)[1] == NOT_IN_SCOPE


def test_T_E4_01_request_stack_directory_is_read_only_for_the_claim_holder(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    stack_id = _stack(app_engine, project, target, "network")
    clock = Clock()
    mcp = _mcp(app_engine, tmp_path, source, [project["slug"]], clock)
    request = _claimed_request(mcp, project, target, f"e401-{uid()}")
    with app_engine.begin() as conn:
        conn.execute(update(requests).where(requests.c.code == request["code"]).values(stack_id=stack_id))

    result = call_tool(mcp, "get_request_stack_directory", request_id=request["code"], lease_token=request["token"])
    assert result == {"request_id": request["code"], "target_key": target["key"], "stack_directory": "network"}

    with pytest.raises(ToolError) as wrong_token:
        call_tool(mcp, "get_request_stack_directory", request_id=request["code"], lease_token=f"wrong-{uid()}")
    assert "wrong-" not in str(wrong_token.value)


def test_T_E4_02_response_has_no_state_or_secret_values(app_engine: Engine, tmp_path: Path, source: Path) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    stack_id = _stack(
        app_engine,
        project,
        target,
        "network",
        state_key_ref="state-ref-name",
        credential_ref="credential-ref-name",
    )
    clock = Clock()
    mcp = _mcp(app_engine, tmp_path, source, [project["slug"]], clock)
    request = _claimed_request(mcp, project, target, f"e402-{uid()}")
    with app_engine.begin() as conn:
        conn.execute(update(requests).where(requests.c.code == request["code"]).values(stack_id=stack_id))

    context = call_tool(mcp, "get_project_stack_context", project_slug=project["slug"])
    stack_view = call_tool(mcp, "get_request_stack_directory", request_id=request["code"], lease_token=request["token"])

    for response in (context, stack_view):
        assert secret_rules_in(repr(response)) == ()
        keys = _keys(response)
        assert "state" not in keys and "account_id" not in keys
        assert "state_key_ref" not in keys and "credential_ref" not in keys
        assert "state-ref-name" not in repr(response) and "credential-ref-name" not in repr(response)
        assert "arn:" not in repr(response)
