"""D-6 (QA recommendation): MCP-level tests for the configuration-only modify and the unmanaged refusal.

The owner rules (decisions item 6 and S4), through the Cursor MCP tool, as the dashboard and the REST API apply them:
- a Terraform-managed, Git-defined item that is not deployed yet is changed by configuration only, when the source
  identity is verified (complete scan, repository, stack, Terraform address, 40-hex revision). It is accepted;
- an unmanaged item is refused with the Import-workflow message, and nothing is written;
- a pending deployment, or a partial source scan, is refused with the not-verified message, and nothing is written.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from mcp.server.fastmcp.exceptions import ToolError
from sqlalchemy import Engine, select

from app.db.inventory import request_inventory_refs
from app.db.schema import requests
from app.services.inventory import MODIFY_REFERENCE_MESSAGES
from tests.db.stage_b_support import make_project, make_target
from tests.db.test_inventory_modify import REVISION, STACK, _item, _stack
from tests.db.test_mcp_modify import _mcp, _modify, _request_count


def _reference_mode(engine: Engine, code: str) -> str | None:
    with engine.connect() as conn:
        value: str | None = conn.execute(
            select(request_inventory_refs.c.reference_mode)
            .join(requests, requests.c.id == request_inventory_refs.c.request_id)
            .where(requests.c.code == code)
        ).scalar_one_or_none()
    return value


def test_D6_config_only_modify_of_a_not_deployed_git_item_is_accepted_over_mcp(
    tmp_path: Path, app_engine: Engine
) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    _stack(app_engine, project, target)
    item, _ = _item(
        app_engine,
        project,
        target,
        deployment="not_deployed",
        ownership="managed",
        stack=STACK,
        terraform_address="aws_subnet.app_a",
        source_revision=REVISION,
    )
    mcp = _mcp(app_engine, tmp_path, [project["slug"]])

    created = _modify(mcp, project, target, str(item))

    assert created["state"] == "Pending"
    assert _reference_mode(app_engine, created["code"]) == "config_only"


def test_D6_unmanaged_item_is_refused_over_mcp_with_the_import_message(tmp_path: Path, app_engine: Engine) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    item, _ = _item(app_engine, project, target, deployment="deployed", ownership="unmanaged")
    mcp = _mcp(app_engine, tmp_path, [project["slug"]])
    before = _request_count(app_engine, project)

    with pytest.raises(ToolError, match=re.escape(MODIFY_REFERENCE_MESSAGES["not_managed"])):
        _modify(mcp, project, target, str(item))

    assert _request_count(app_engine, project) == before


@pytest.mark.parametrize(
    ("deployment", "source_status"),
    [("pending", "ok"), ("not_deployed", "partial")],
)
def test_D6_pending_deployment_or_partial_source_is_refused_over_mcp(
    tmp_path: Path, app_engine: Engine, deployment: str, source_status: str
) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    _stack(app_engine, project, target)
    item, _ = _item(
        app_engine,
        project,
        target,
        deployment=deployment,
        ownership="managed",
        stack=STACK,
        terraform_address="aws_subnet.app_a",
        source_revision=REVISION,
        source_status=source_status,
    )
    mcp = _mcp(app_engine, tmp_path, [project["slug"]])
    before = _request_count(app_engine, project)

    with pytest.raises(ToolError, match=re.escape(MODIFY_REFERENCE_MESSAGES["not_verified"])):
        _modify(mcp, project, target, str(item))

    assert _request_count(app_engine, project) == before
