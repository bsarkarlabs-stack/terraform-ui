"""Approved modify rule (the backend is the source of resource identity for a modify), on PostgreSQL.

One validation path (create_request) serves the dashboard (REST) and Cursor (MCP). A modify must name a valid inventory
item of its own project and target. resource_reference is derived from that item's stored Terraform address. A caller's
resource_reference is accepted only when it equals that address exactly. A refusal writes no request, no job and no
reference row. The same rules and the same messages apply to both origins.
"""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

import pytest
from mcp.server.fastmcp.exceptions import ToolError
from sqlalchemy import Engine, func, select

from app.db.inventory import request_inventory_refs
from app.db.schema import jobs, requests
from app.mcp_server import build_mcp
from app.services.activity import ActivityLog
from tests.db.helpers import uid
from tests.db.stage_b_support import Clock, call_tool, make_source_repo, make_target, queue_for
from tests.db.test_inventory_modify import _item
from tests.db.test_inventory_modify_api import _target
from tests.db.test_requests_api import GOOD_BODY, _client, _headers, _project

URL_TEMPLATE = "/api/v1/projects/{slug}/requests"
ADDRESS = "aws_subnet.app_a"  # the stored Terraform address of the item _item() creates for aws_subnet
MISMATCH = "resource_reference does not match the inventory item's Terraform address"
NEEDS_ITEM = "a modify request must reference an inventory item of this target"


def _body(item_id: str | None, configuration: dict[str, Any] | None = None) -> dict[str, Any]:
    body: dict[str, Any] = GOOD_BODY | {
        "operation": "modify",
        "configuration": configuration if configuration is not None else {"cidr_block": "10.10.4.0/24"},
    }
    if item_id is not None:
        body["existing_item_id"] = item_id
    return body


def _scope(project: dict[str, Any]) -> dict[str, Any]:
    return {"id": project["project_id"]}


def _counts(engine: Engine, project: dict[str, Any]) -> tuple[int, int, int]:
    pid = project["project_id"]
    with engine.connect() as conn:
        requests_n = conn.execute(
            select(func.count()).select_from(requests).where(requests.c.project_id == pid)
        ).scalar_one()
        jobs_n = conn.execute(select(func.count()).select_from(jobs).where(jobs.c.project_id == pid)).scalar_one()
        refs_n = conn.execute(
            select(func.count()).select_from(request_inventory_refs).where(request_inventory_refs.c.project_id == pid)
        ).scalar_one()
    return int(requests_n), int(jobs_n), int(refs_n)


def _stored_configuration(engine: Engine, code: str) -> dict[str, Any]:
    with engine.connect() as conn:
        value: dict[str, Any] = conn.execute(
            select(requests.c.configuration).where(requests.c.code == code)
        ).scalar_one()
    return value


def _ref_item(engine: Engine, code: str) -> uuid.UUID | None:
    with engine.connect() as conn:
        row = conn.execute(
            select(request_inventory_refs.c.item_id)
            .join(requests, requests.c.id == request_inventory_refs.c.request_id)
            .where(requests.c.code == code)
        ).first()
    return None if row is None else uuid.UUID(str(row.item_id))


def _rest_post(client: Any, slug: str, body: dict[str, Any], key: str) -> Any:
    return client.post(URL_TEMPLATE.format(slug=slug), json=body, headers=_headers(key))


# --- Case 1: valid item ID without resource_reference is derived and stored -------------------------------------------


def test_case1_valid_item_without_reference_is_derived_from_the_stored_address(
    tmp_path: Path, app_engine: Engine
) -> None:
    project = _project(app_engine, "requester")
    target = _target(app_engine, project)
    item, _ = _item(app_engine, _scope(project), {"id": target["id"]})

    with _client(tmp_path, app_engine, project["login"]) as client:
        created = _rest_post(client, project["slug"], _body(str(item)), "c1")

    assert created.status_code == 201, created.text
    code = created.json()["code"]
    assert _stored_configuration(app_engine, code)["resource_reference"] == ADDRESS
    assert _ref_item(app_engine, code) == item


# --- Case 2: valid item ID with a matching reference is accepted ----------------------------------------------------


def test_case2_valid_item_with_a_matching_reference_is_accepted(tmp_path: Path, app_engine: Engine) -> None:
    project = _project(app_engine, "requester")
    target = _target(app_engine, project)
    item, _ = _item(app_engine, _scope(project), {"id": target["id"]})
    configuration = {"resource_reference": ADDRESS, "cidr_block": "10.10.4.0/24"}

    with _client(tmp_path, app_engine, project["login"]) as client:
        created = _rest_post(client, project["slug"], _body(str(item), configuration), "c2")

    assert created.status_code == 201, created.text
    assert _stored_configuration(app_engine, created.json()["code"])["resource_reference"] == ADDRESS


# --- Case 3: mismatched item ID and reference is refused and nothing is persisted -----------------------------------


def test_case3_mismatched_reference_is_refused_and_writes_nothing(tmp_path: Path, app_engine: Engine) -> None:
    project = _project(app_engine, "requester")
    target = _target(app_engine, project)
    item, _ = _item(app_engine, _scope(project), {"id": target["id"]})
    before = _counts(app_engine, project)

    with _client(tmp_path, app_engine, project["login"]) as client:
        refused = _rest_post(
            client,
            project["slug"],
            _body(str(item), {"resource_reference": "aws_subnet.other", "cidr_block": "10.10.4.0/24"}),
            "c3",
        )

    assert refused.status_code == 400, refused.text
    assert refused.json()["detail"] == MISMATCH
    assert _counts(app_engine, project) == before  # no request, no job, no reference row


# --- Case 4: cross-project and cross-target items share one refusal, so none can be probed --------------------------


def test_case4_foreign_project_and_other_target_items_get_the_unknown_item_answer(
    tmp_path: Path, app_engine: Engine
) -> None:
    project = _project(app_engine, "requester")
    other_project = _project(app_engine, "requester")
    other_target = _target(app_engine, other_project)
    foreign_item, _ = _item(app_engine, _scope(other_project), {"id": other_target["id"]})
    other_target_here = make_target(app_engine, _scope(project))
    sibling_item, _ = _item(app_engine, _scope(project), other_target_here)
    unknown_item = uuid.uuid4()
    before = _counts(app_engine, project)

    answers: dict[str, tuple[int, str]] = {}
    with _client(tmp_path, app_engine, project["login"]) as client:
        for label, item in (("foreign", foreign_item), ("other_target", sibling_item), ("unknown", unknown_item)):
            response = _rest_post(client, project["slug"], _body(str(item)), f"c4{label[:3]}")
            answers[label] = (response.status_code, response.json()["detail"])

    assert answers["foreign"] == answers["unknown"] == answers["other_target"]
    assert answers["unknown"][0] == 404
    assert _counts(app_engine, project) == before


# --- Case 5: missing or invalid item ID is rejected ----------------------------------------------------------------


def test_case5_missing_item_is_refused_with_the_item_message(tmp_path: Path, app_engine: Engine) -> None:
    project = _project(app_engine, "requester")
    before = _counts(app_engine, project)
    with _client(tmp_path, app_engine, project["login"]) as client:
        missing = _rest_post(
            client, project["slug"], _body(None, {"resource_reference": ADDRESS, "cidr_block": "10.10.4.0/24"}), "c5a"
        )
        bare = _rest_post(client, project["slug"], _body(None), "c5b")

    assert missing.status_code == 400
    assert missing.json()["detail"].startswith(NEEDS_ITEM)
    assert bare.status_code == 400
    assert "resource_reference" in bare.json()["detail"]  # the message says where resource_reference comes from
    assert _counts(app_engine, project) == before


def test_case5_invalid_item_id_is_refused_and_writes_nothing(tmp_path: Path, app_engine: Engine) -> None:
    project = _project(app_engine, "requester")
    before = _counts(app_engine, project)
    with _client(tmp_path, app_engine, project["login"]) as client:
        response = _rest_post(client, project["slug"], _body("not-an-id"), "c5c")
    assert response.status_code in (400, 422)
    assert _counts(app_engine, project) == before


# --- Case 6: Cursor (MCP) and dashboard (REST) follow the same rules --------------------------------------------------


def _mcp(engine: Engine, tmp_path: Path, slugs: list[str]) -> Any:
    clock = Clock()
    queue = queue_for(engine, tmp_path / "work", make_source_repo(tmp_path), frozenset(slugs), clock)
    return build_mcp(queue, ActivityLog(tmp_path / "work"), engine)


def _cursor(mcp: Any, project: dict[str, Any], item_id: str | None, configuration: dict[str, Any], key: str) -> Any:
    arguments: dict[str, Any] = {
        "project_slug": project["slug"],
        "holder": "cursor-owner",
        "target_key": "unified-uat",
        "operation": "modify",
        "resource_type": "aws_subnet",
        "summary": "Cursor modify",
        "configuration": configuration,
        "idempotency_key": f"c6-{uid()}-key",
    }
    if item_id is not None:
        arguments["existing_item_id"] = item_id
    if key:
        arguments["idempotency_key"] = f"{key}-{uid()}-key"
    result: Any = call_tool(mcp, "create_request_from_cursor", **arguments)
    return result


def test_case6_cursor_origin_derives_the_reference_and_refuses_the_same_way(tmp_path: Path, app_engine: Engine) -> None:
    project = _project(app_engine, "requester")
    target = _target(app_engine, project)
    item, _ = _item(app_engine, _scope(project), {"id": target["id"]})

    other = _project(app_engine, "requester")
    other_target = _target(app_engine, other)
    foreign_item, _ = _item(app_engine, _scope(other), {"id": other_target["id"]})
    mcp = _mcp(app_engine, tmp_path, [project["slug"], other["slug"]])
    accepted = _cursor(mcp, project, str(item), {"cidr_block": "10.10.4.0/24"}, "c6a")
    assert accepted["created"] is True
    assert _stored_configuration(app_engine, accepted["code"])["resource_reference"] == ADDRESS
    assert _ref_item(app_engine, accepted["code"]) == item

    before = _counts(app_engine, project)

    with pytest.raises(ToolError) as mismatch:
        _cursor(mcp, project, str(item), {"resource_reference": "aws_subnet.other"}, "c6b")
    with pytest.raises(ToolError) as foreign:
        _cursor(mcp, project, str(foreign_item), {"cidr_block": "10.10.4.0/24"}, "c6c")
    with pytest.raises(ToolError) as unknown:
        _cursor(mcp, project, str(uuid.uuid4()), {"cidr_block": "10.10.4.0/24"}, "c6d")
    assert MISMATCH in str(mismatch.value)
    assert str(foreign.value) == str(unknown.value)  # a foreign item cannot be told from an unknown one on Cursor
    assert _counts(app_engine, project) == before  # refused on Cursor too: nothing persisted

    with _client(tmp_path, app_engine, project["login"]) as client:
        rest = _rest_post(client, project["slug"], _body(str(item), {"resource_reference": "aws_subnet.other"}), "c6d")
    assert rest.json()["detail"] == MISMATCH  # the same message on both origins


def test_case6_cursor_origin_missing_item_gets_the_item_message(tmp_path: Path, app_engine: Engine) -> None:
    project = _project(app_engine, "requester")
    mcp = _mcp(app_engine, tmp_path, [project["slug"]])
    before = _counts(app_engine, project)
    with pytest.raises(ToolError, match="inventory item"):
        _cursor(mcp, project, None, {"resource_reference": ADDRESS}, "c6e")
    assert _counts(app_engine, project) == before


# --- Case 7: persisted request and idempotency use the canonical identity -------------------------------------------


def test_case7_idempotency_uses_the_canonical_identity(tmp_path: Path, app_engine: Engine) -> None:
    project = _project(app_engine, "requester")
    target = _target(app_engine, project)
    item, _ = _item(app_engine, _scope(project), {"id": target["id"]})
    key = f"c7-{uid()}"
    headers = {"Idempotency-Key": f"{key}-key"}
    url = URL_TEMPLATE.format(slug=project["slug"])

    with _client(tmp_path, app_engine, project["login"]) as client:
        first = client.post(url, json=_body(str(item), {"cidr_block": "10.10.4.0/24"}), headers=headers)
        # The same request with the reference the caller may now also send: the canonical identity is the same,
        # so it replays the first request instead of creating a second one.
        replay = client.post(
            url,
            json=_body(str(item), {"resource_reference": ADDRESS, "cidr_block": "10.10.4.0/24"}),
            headers=headers,
        )
        # A different reference under the same key is refused before the idempotency record is read.
        conflict = client.post(
            url,
            json=_body(str(item), {"resource_reference": "aws_subnet.other", "cidr_block": "10.10.4.0/24"}),
            headers=headers,
        )

    assert first.status_code == 201, first.text
    assert replay.status_code == 200, replay.text
    assert replay.json()["code"] == first.json()["code"]
    assert conflict.status_code == 400
    assert conflict.json()["detail"] == MISMATCH
    assert _stored_configuration(app_engine, first.json()["code"])["resource_reference"] == ADDRESS
    assert _counts(app_engine, project)[0] == 1  # one request for the key
