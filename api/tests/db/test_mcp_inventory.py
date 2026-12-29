"""D.9 on real PostgreSQL 16, through the MCP tool interface: get_aws_inventory and get_project_context.

T-D9-01: a project outside the agent's scope is refused by both tools with the same message as an unknown project, and
a target key from another project is not a hint. T-D9-02: the output carries only the allowlisted fields; attributes,
account references and regions never leave the service. T-D9-03: both tools are listed, and every successful call
writes an mcp.read audit row.

No AWS call: the inventory rows are written directly with the Core tables.
"""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from sqlalchemy import Engine, insert, select, update

from app.db.inventory import discovery_runs, inventory_items
from app.db.schema import audit_events, targets
from app.mcp_server import build_mcp
from app.services.activity import ActivityLog
from app.services.inventory import AGENT_ITEM_FIELDS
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


@pytest.fixture
def source(tmp_path: Path) -> Path:
    return make_source_repo(tmp_path)


def _mcp(app_engine: Engine, tmp_path: Path, source: Path, slugs: list[str]) -> FastMCP:
    queue: RequestQueue = queue_for(app_engine, tmp_path / "work", source, frozenset(slugs), Clock())
    return build_mcp(queue, ActivityLog(tmp_path / "work"), app_engine)


def _item(engine: Engine, project: dict[str, Any], target: dict[str, Any], resource_type: str, **overrides: Any) -> str:
    """One finished run and one inventory item for the target. Returns the item identifier."""
    identifier = overrides.pop("identifier", f"{resource_type}-{uid()}")
    with engine.begin() as conn:
        run_id = conn.execute(
            insert(discovery_runs)
            .values(
                project_id=project["id"],
                target_id=target["id"],
                account_ref="ref-secret-acct",
                region="us-east-1",
                kind="aws",
                status="succeeded",
                idempotency_key=f"seed-{uid()}",
                requested_by="seed",
                item_count=1,
                finished_at=datetime.now(UTC),
            )
            .returning(discovery_runs.c.id)
        ).scalar_one()
        values: dict[str, Any] = {
            "project_id": project["id"],
            "target_id": target["id"],
            "account_ref": "ref-secret-acct",
            "region": "us-east-1",
            "stack": "network",
            "terraform_address": "aws_subnet.private_a",
            "resource_type": resource_type,
            "identifier": identifier,
            "name": "sbe-private-a",
            "source_status": "ok",
            "deployment_status": "deployed",
            "ownership_status": "managed",
            "attributes": {"cidr_block": "10.20.1.0/24", "api_secret": "hunter2-value"},
            "observed_run_id": run_id,
            "observed_at": datetime.now(UTC),
        }
        values.update(overrides)
        conn.execute(insert(inventory_items).values(**values))
    return identifier


def _mcp_reads(engine: Engine, project_id: uuid.UUID) -> list[Any]:
    with engine.connect() as conn:
        return list(
            conn.execute(
                select(audit_events.c.actor_type, audit_events.c.target_type, audit_events.c.detail)
                .where(audit_events.c.project_id == project_id, audit_events.c.action == "mcp.read")
                .order_by(audit_events.c.id)
            ).all()
        )


# --- T-D9-01: out-of-scope project is refused; a foreign target key is not a hint -----------------------------------


def test_T_D9_01_an_out_of_scope_project_is_refused_with_the_same_message_as_an_unknown_one(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    mine = make_project(app_engine)
    theirs = make_project(app_engine)
    target = make_target(app_engine, theirs)
    _item(app_engine, theirs, target, "subnet")
    mcp = _mcp(app_engine, tmp_path, source, [mine["slug"]])

    # FastMCP prefixes every tool error with "Error executing tool <name>: ", so compare the part after the prefix.
    reasons = set()
    for slug in (theirs["slug"], f"missing-{uid()}"):
        with pytest.raises(ToolError) as refused:
            call_tool(mcp, "get_aws_inventory", project_slug=slug, target_key=target["key"])
        reasons.add(str(refused.value).split(": ", 1)[1])
        with pytest.raises(ToolError) as context_refused:
            call_tool(mcp, "get_project_context", project_slug=slug)
        reasons.add(str(context_refused.value).split(": ", 1)[1])
    assert reasons == {NOT_IN_SCOPE}  # one message for every out-of-scope or unknown project

    # The refused calls wrote no mcp.read row for the other project.
    assert _mcp_reads(app_engine, theirs["id"]) == []


def test_T_D9_01_a_target_key_from_another_project_is_not_a_hint(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    mine = make_project(app_engine)
    theirs = make_project(app_engine)
    foreign_target = make_target(app_engine, theirs)
    _item(app_engine, theirs, foreign_target, "vpc")
    make_target(app_engine, mine)
    mcp = _mcp(app_engine, tmp_path, source, [mine["slug"]])

    # M4 rule for MCP: an unknown target answers exactly as an out-of-scope one.
    with pytest.raises(ToolError, match=NOT_IN_SCOPE):
        call_tool(mcp, "get_aws_inventory", project_slug=mine["slug"], target_key=foreign_target["key"])


def test_T_D9_01_a_restricted_target_is_not_open_to_the_agent(app_engine: Engine, tmp_path: Path, source: Path) -> None:
    project = make_project(app_engine)
    user = make_user(app_engine, project, "requester")
    target = make_target(app_engine, project, restricted_to=[(user, "requester")])
    _item(app_engine, project, target, "subnet")
    mcp = _mcp(app_engine, tmp_path, source, [project["slug"]])

    # M4 rule for MCP: a hidden (restricted) target answers exactly as an unknown one.
    with pytest.raises(ToolError, match=NOT_IN_SCOPE):
        call_tool(mcp, "get_aws_inventory", project_slug=project["slug"], target_key=target["key"])


def _denied_target_keys(engine: Engine, project_id: uuid.UUID) -> set[str]:
    with engine.connect() as conn:
        rows = conn.execute(
            select(audit_events.c.target_id).where(
                audit_events.c.project_id == project_id,
                audit_events.c.action == "access.denied",
                audit_events.c.target_type == "target",
            )
        ).all()
    return {str(row.target_id) for row in rows}


def _set_status(engine: Engine, project: dict[str, Any], key: str, status: str) -> None:
    with engine.begin() as conn:
        conn.execute(
            update(targets).where(targets.c.project_id == project["id"], targets.c.key == key).values(status=status)
        )


def _refusal_text(error: ToolError) -> str:
    return str(error).split(": ", 1)[1]


@pytest.mark.parametrize("case", ["hidden", "unknown", "inactive"])
def test_m4_get_aws_inventory_hidden_unknown_and_inactive_get_one_answer(
    app_engine: Engine, tmp_path: Path, source: Path, case: str
) -> None:
    project = make_project(app_engine)
    user = make_user(app_engine, project, "requester")
    visible = make_target(app_engine, project)
    if case == "hidden":
        key = make_target(app_engine, project, restricted_to=[(user, "requester")])["key"]
    elif case == "inactive":
        key = make_target(app_engine, project)["key"]
        _set_status(app_engine, project, key, "disabled")  # targets.status allows only active and disabled
    else:
        key = f"no-such-{uid()}"
    _item(app_engine, project, visible, "subnet")
    mcp = _mcp(app_engine, tmp_path, source, [project["slug"]])

    with pytest.raises(ToolError) as refused:
        call_tool(mcp, "get_aws_inventory", project_slug=project["slug"], target_key=key)
    assert _refusal_text(refused.value) == NOT_IN_SCOPE
    # Each refusal leaves an access.denied row for the target key (kept, though the call failed).
    assert key in _denied_target_keys(app_engine, project["id"])


def test_m4_get_aws_inventory_a_visible_target_is_still_answered(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    _item(app_engine, project, target, "subnet")
    mcp = _mcp(app_engine, tmp_path, source, [project["slug"]])

    items = call_tool(mcp, "get_aws_inventory", project_slug=project["slug"], target_key=target["key"])
    assert len(items) == 1


@pytest.mark.parametrize("case", ["hidden", "unknown", "inactive"])
def test_m4_create_request_from_cursor_hidden_unknown_and_inactive_get_one_answer(
    app_engine: Engine, tmp_path: Path, source: Path, case: str
) -> None:
    project = make_project(app_engine)
    user = make_user(app_engine, project, "requester")
    visible = make_target(app_engine, project)
    if case == "hidden":
        key = make_target(app_engine, project, restricted_to=[(user, "requester")])["key"]
    elif case == "inactive":
        key = make_target(app_engine, project)["key"]
        _set_status(app_engine, project, key, "disabled")  # targets.status allows only active and disabled
    else:
        key = f"no-such-{uid()}"
    mcp = _mcp(app_engine, tmp_path, source, [project["slug"]])
    arguments = {
        "project_slug": project["slug"],
        "holder": "agent-m4",
        "target_key": key,
        "operation": "create",
        "resource_type": "aws_subnet",
        "summary": "Subnet for the web tier",
        "configuration": {"vpc_id": "vpc-mock-01", "cidr_block": "10.10.4.0/24", "availability_zone": "mock-az-a"},
        "idempotency_key": f"m4-{uid()}-key",
    }

    with pytest.raises(ToolError) as refused:
        call_tool(mcp, "create_request_from_cursor", **arguments)
    assert _refusal_text(refused.value) == NOT_IN_SCOPE
    assert key in _denied_target_keys(app_engine, project["id"])
    assert visible["key"] not in _denied_target_keys(app_engine, project["id"])  # the visible target is not refused


# --- T-D9-02: the output is allowlisted ------------------------------------------------------------------------------


def test_T_D9_02_inventory_output_carries_only_the_allowlisted_fields(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    subnet_id = _item(app_engine, project, target, "subnet", identifier=f"subnet-{uid()}")
    _item(app_engine, project, target, "vpc", identifier=f"vpc-{uid()}", deployment_status="not_verified")
    mcp = _mcp(app_engine, tmp_path, source, [project["slug"]])

    items = call_tool(mcp, "get_aws_inventory", project_slug=project["slug"], target_key=target["key"])
    assert len(items) == 2
    for item in items:
        assert set(item) == set(AGENT_ITEM_FIELDS)
        assert item["target"] == target["key"]
    dumped = json.dumps(items)
    assert "hunter2-value" not in dumped
    assert "ref-secret-acct" not in dumped
    assert "10.20.1.0/24" not in dumped
    assert "us-east-1" not in dumped
    assert "run_id" not in dumped and "observed_run_id" not in dumped

    # Unverified items keep their status: they are never reported as deployed by the tool.
    vpc = next(item for item in items if item["resource_type"] == "vpc")
    assert vpc["deployment_status"] == "not_verified"
    assert any(item["identifier"] == subnet_id for item in items)

    only_subnets = call_tool(
        mcp, "get_aws_inventory", project_slug=project["slug"], target_key=target["key"], resource_type="subnet"
    )
    assert [item["resource_type"] for item in only_subnets] == ["subnet"]
    with pytest.raises(ToolError, match="unknown resource type"):
        call_tool(
            mcp, "get_aws_inventory", project_slug=project["slug"], target_key=target["key"], resource_type="bucket"
        )


def test_T_D9_02_project_context_output_is_allowlisted(app_engine: Engine, tmp_path: Path, source: Path) -> None:
    project = make_project(app_engine)
    make_target(app_engine, project)
    mcp = _mcp(app_engine, tmp_path, source, [project["slug"]])

    context = call_tool(mcp, "get_project_context", project_slug=project["slug"])
    assert set(context) == {"project", "name", "targets", "resource_types"}
    assert context["targets"]
    for target in context["targets"]:
        assert set(target) == {"key", "label", "environment", "region_label", "restricted"}
    assert "account" not in json.dumps(context).lower()


# --- T-D9-03: both tools are listed; every successful call writes an mcp.read audit row -------------------------------


def test_T_D9_03_both_tools_are_listed_and_each_read_is_audited(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    _item(app_engine, project, target, "subnet")
    mcp = _mcp(app_engine, tmp_path, source, [project["slug"]])

    listed = {tool.name for tool in asyncio.run(mcp.list_tools())}
    assert {"get_aws_inventory", "get_project_context"} <= listed

    call_tool(mcp, "get_aws_inventory", project_slug=project["slug"], target_key=target["key"])
    call_tool(mcp, "get_project_context", project_slug=project["slug"])

    reads = _mcp_reads(app_engine, project["id"])
    assert [(row.actor_type, row.target_type) for row in reads] == [("agent", "target"), ("agent", "project")]
    assert reads[0].detail == {"permission": "read", "count": 1}
    assert reads[1].detail["permission"] == "read"
