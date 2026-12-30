"""Subnet and security-group rules in the shared request service, for both origins (master 13.2, 17.1).

The same refused and accepted configurations go to the generic portal route (POST /requests) and to the Cursor path
(MCP create_request_from_cursor). A refusal stores no request and no job.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from mcp.server.fastmcp.exceptions import ToolError
from sqlalchemy import Engine, func, insert, select, update

from app.db.inventory import inventory_items
from app.db.schema import jobs, repository_connections, requests, stacks, target_memberships, targets
from app.services.activity import ActivityLog
from tests.db.helpers import uid
from tests.db.stage_b_support import (
    Clock,
    build_agent_mcp,
    call_tool,
    make_source_repo,
    make_user,
    queue_for,
)
from tests.db.test_network_form_requests import _seed
from tests.db.test_requests_api import _client, _headers, _project

SUBNET = {
    "vpc_id": "vpc-aaa",
    "subnet_name": "app-private-a",
    "cidr_block": "10.20.3.0/24",
    "availability_zone": "az-a",
    "route_table_id": "rtb-aaa",
}
GROUP = {
    "vpc_id": "vpc-aaa",
    "group_name": "app-web",
    "direction": "ingress",
    "protocol": "tcp",
    "from_port": 443,
    "to_port": 443,
    "cidr": "10.20.0.0/16",
    "affected_consumers": "web service",
}
REFUSED: tuple[tuple[str, str, dict[str, Any], str], ...] = (
    ("world-open ingress", "aws_security_group", GROUP | {"cidr": "0.0.0.0/0"}, "cidr"),
    ("every protocol", "aws_security_group", GROUP | {"protocol": "all", "from_port": None}, "protocol"),
    ("every port", "aws_security_group", GROUP | {"from_port": 1, "to_port": 65535}, "to_port"),
    ("foreign group", "aws_security_group", GROUP | {"cidr": None, "source_group_id": "sg-zzz"}, "source_group_id"),
    ("hidden rule key", "aws_security_group", GROUP | {"ingress": [{"cidr_blocks": ["0.0.0.0/0"]}]}, "configuration"),
    ("port as text", "aws_security_group", GROUP | {"from_port": "1"}, "from_port"),
    ("empty group", "aws_security_group", {}, "vpc_id"),
    ("overlap", "aws_subnet", SUBNET | {"cidr_block": "10.20.2.128/25"}, "cidr"),
    ("outside the VPC", "aws_subnet", SUBNET | {"cidr_block": "10.99.0.0/24"}, "cidr"),
    ("fields left out", "aws_subnet", {"vpc_id": "vpc-aaa", "cidr_block": "10.20.3.0/24"}, "route_table_id"),
    ("unknown VPC", "aws_subnet", SUBNET | {"vpc_id": "vpc-zzz"}, "vpc_id"),
)


def _target(
    engine: Engine,
    project: dict[str, Any],
    key: str,
    restricted_to: list[tuple[dict[str, Any], str]] | None = None,
) -> dict[str, Any]:
    """A target whose key cannot be read as a 12-digit account ID (uid() is 12 hex digits)."""
    with engine.begin() as conn:
        target_id = conn.execute(
            insert(targets)
            .values(project_id=project["id"], key=key, label=key, environment="uat", region_label="mock-region")
            .returning(targets.c.id)
        ).scalar_one()
        for user, role in restricted_to or []:
            conn.execute(
                insert(target_memberships).values(
                    project_id=project["id"], target_id=target_id, user_id=user["id"], role=role
                )
            )
    return {"id": target_id, "key": key}


def _setup(engine: Engine) -> tuple[dict[str, Any], dict[str, Any]]:
    project = _project(engine, "requester")
    project["id"] = project["project_id"]
    target = _target(engine, project, "net-aaa")
    _seed(engine, project, target["id"], "aaa", "10.20")
    return project, target


def _stored(engine: Engine, project: dict[str, Any]) -> tuple[int, int]:
    with engine.connect() as conn:
        return tuple(  # type: ignore[return-value]
            conn.execute(
                select(func.count()).select_from(table).where(table.c.project_id == project["id"])
            ).scalar_one()
            for table in (requests, jobs)
        )


def _body(target: dict[str, Any], resource_type: str, configuration: dict[str, Any]) -> dict[str, Any]:
    return {
        "target_key": target["key"],
        "operation": "create",
        "resource_type": resource_type,
        "summary": "Network rule check",
        "configuration": configuration,
    }


def _cursor(engine: Engine, tmp_path: Path, project: dict[str, Any]) -> Any:
    queue = queue_for(
        engine, tmp_path / "work", make_source_repo(tmp_path / uid()), frozenset({project["slug"]}), Clock()
    )
    return build_agent_mcp(queue, ActivityLog(tmp_path / "work"), engine)


def _cursor_create(mcp: Any, project: dict[str, Any], body: dict[str, Any]) -> Any:
    return call_tool(
        mcp,
        "create_request_from_cursor",
        project_slug=project["slug"],
        holder="creator",
        idempotency_key=f"rules-{uid()}",
        **body,
    )


@pytest.mark.parametrize(("name", "resource_type", "configuration", "field"), REFUSED, ids=[r[0] for r in REFUSED])
def test_both_origins_refuse_and_store_nothing(
    app_engine: Engine, tmp_path: Path, name: str, resource_type: str, configuration: dict[str, Any], field: str
) -> None:
    project, target = _setup(app_engine)
    body = _body(target, resource_type, configuration)

    with _client(tmp_path, app_engine, project["login"]) as client:
        portal = client.post(f"/api/v1/projects/{project['slug']}/requests", json=body, headers=_headers())
    with pytest.raises(ToolError) as cursor:
        _cursor_create(_cursor(app_engine, tmp_path, project), project, body)

    assert portal.status_code == 400, portal.text
    detail = portal.json()["detail"]
    assert detail.startswith("configuration refused: ") and f"{field}: " in detail
    assert detail in str(cursor.value), "the two origins give the same refusal"
    assert _stored(app_engine, project) == (0, 0)


@pytest.mark.parametrize("resource_type", ["aws_security_group", "aws_subnet"])
def test_both_origins_accept_a_valid_configuration(app_engine: Engine, tmp_path: Path, resource_type: str) -> None:
    project, target = _setup(app_engine)
    portal_config = GROUP if resource_type == "aws_security_group" else SUBNET
    # A different configuration for the second origin: an identical open request is refused.
    change = {"group_name": "app-web-2"} if resource_type == "aws_security_group" else {"cidr_block": "10.20.4.0/24"}

    with _client(tmp_path, app_engine, project["login"]) as client:
        portal = client.post(
            f"/api/v1/projects/{project['slug']}/requests",
            json=_body(target, resource_type, portal_config),
            headers=_headers(),
        )
    cursor = _cursor_create(
        _cursor(app_engine, tmp_path, project), project, _body(target, resource_type, portal_config | change)
    )

    assert portal.status_code == 201, portal.text
    assert (portal.json()["origin"], cursor["origin"]) == ("dashboard", "cursor")
    assert _stored(app_engine, project) == (2, 2)


def test_outside_local_a_subnet_on_a_target_without_facts_is_refused(
    app_engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _project(app_engine, "requester")
    project["id"] = project["project_id"]
    target = _target(app_engine, project, "net-nofacts")
    monkeypatch.setenv("APP_ENV", "production")

    with pytest.raises(ToolError, match="vpc_id: VPC not found"):
        _cursor_create(_cursor(app_engine, tmp_path, project), project, _body(target, "aws_subnet", SUBNET))

    assert _stored(app_engine, project) == (0, 0)


def _managed_group(engine: Engine, project: dict[str, Any], target: dict[str, Any]) -> str:
    """A managed, deployed security group of the target, so a modify can name it."""
    columns = inventory_items.c
    with engine.begin() as conn:
        run_id = conn.execute(
            select(columns.observed_run_id).where(columns.target_id == target["id"]).limit(1)
        ).scalar_one()
        item = conn.execute(
            insert(inventory_items)
            .values(
                project_id=project["id"],
                target_id=target["id"],
                account_ref="ref-test",
                region="mock-region",
                resource_type="security_group",
                identifier="sg-managed",
                terraform_address="aws_security_group.web",
                stack="stacks/network",
                source_status="ok",
                deployment_status="deployed",
                ownership_status="managed",
                attributes={"vpc_id": "vpc-aaa"},
                observed_run_id=run_id,
            )
            .returning(columns.id)
        ).scalar_one()
    return str(item)


def test_a_security_group_modify_cannot_open_broad_ingress_from_either_origin(
    app_engine: Engine, tmp_path: Path
) -> None:
    project, target = _setup(app_engine)
    item = _managed_group(app_engine, project, target)
    broad = _body(target, "aws_security_group", GROUP | {"cidr": "0.0.0.0/0"})
    broad |= {"operation": "modify", "existing_item_id": item}

    with _client(tmp_path, app_engine, project["login"]) as client:
        url = f"/api/v1/projects/{project['slug']}/requests"
        refused = client.post(url, json=broad, headers=_headers())
        with pytest.raises(ToolError, match="cidr: Broad ingress is denied"):
            _cursor_create(_cursor(app_engine, tmp_path, project), project, broad)
        assert refused.status_code == 400 and "cidr: Broad ingress is denied" in refused.json()["detail"]
        assert _stored(app_engine, project) == (0, 0)
        narrow = client.post(url, json=broad | {"configuration": GROUP}, headers=_headers())

    assert narrow.status_code == 201, narrow.text


def test_a_hidden_target_answers_404_before_any_rule_is_read(app_engine: Engine, tmp_path: Path) -> None:
    project, _ = _setup(app_engine)
    owner = make_user(app_engine, project, "requester")
    hidden = _target(app_engine, project, "net-hidden", restricted_to=[(owner, "requester")])
    _seed(app_engine, project, hidden["id"], "bbb", "10.30")
    bad = GROUP | {"cidr": "0.0.0.0/0"}

    with _client(tmp_path, app_engine, project["login"]) as client:
        url = f"/api/v1/projects/{project['slug']}/requests"
        answers = [
            client.post(url, json=_body({"key": key}, "aws_security_group", bad), headers=_headers())
            for key in (hidden["key"], "no-such-target")
        ]
    for key in (hidden["key"], "no-such-target"):
        with pytest.raises(ToolError, match="Request not found or not in this agent"):
            body = _body({"key": key}, "aws_security_group", bad)
            _cursor_create(_cursor(app_engine, tmp_path, project), project, body)

    assert [(a.status_code, a.json()) for a in answers] == [(404, {"detail": "not found"})] * 2
    assert _stored(app_engine, project) == (0, 0)


def test_a_stored_request_is_replayed_after_the_inventory_changes(app_engine: Engine, tmp_path: Path) -> None:
    project, target = _setup(app_engine)
    body = _body(target, "aws_subnet", SUBNET)
    key = _headers()

    with _client(tmp_path, app_engine, project["login"]) as client:
        url = f"/api/v1/projects/{project['slug']}/requests"
        first = client.post(url, json=body, headers=key)
        _seed(app_engine, project, target["id"], "ccc", "10.20")  # now 10.20.x has more inventory
        with app_engine.begin() as conn:
            run_id = conn.execute(
                select(inventory_items.c.observed_run_id)
                .where(inventory_items.c.identifier == "vpc-ccc")
                .where(inventory_items.c.target_id == target["id"])
            ).scalar_one()
            conn.execute(
                insert(inventory_items).values(
                    project_id=project["id"],
                    target_id=target["id"],
                    account_ref="ref-test",
                    region="mock-region",
                    resource_type="subnet",
                    identifier="subnet-clash",
                    source_status="ok",
                    deployment_status="deployed",
                    ownership_status="unmanaged",
                    attributes={"vpc_id": "vpc-aaa", "cidr_block": "10.20.3.0/24"},
                    observed_run_id=run_id,
                )
            )
        replay = client.post(url, json=body, headers=key)
        fresh = client.post(url, json=body, headers=_headers())

    assert (first.status_code, replay.status_code) == (201, 200), replay.text
    assert replay.json()["code"] == first.json()["code"]
    assert fresh.status_code == 400 and "cidr: Overlaps" in fresh.json()["detail"]
    assert _stored(app_engine, project) == (1, 1)


def _managed_subnet(engine: Engine, project: dict[str, Any], target: dict[str, Any]) -> str:
    """A managed, deployed subnet of the target, so a modify can name it."""
    columns = inventory_items.c
    with engine.begin() as conn:
        run_id = conn.execute(
            select(columns.observed_run_id).where(columns.target_id == target["id"]).limit(1)
        ).scalar_one()
        item = conn.execute(
            insert(inventory_items)
            .values(
                project_id=project["id"],
                target_id=target["id"],
                account_ref="ref-test",
                region="mock-region",
                resource_type="subnet",
                identifier="subnet-managed",
                terraform_address="aws_subnet.app_a",
                stack="stacks/network",
                source_status="ok",
                deployment_status="deployed",
                ownership_status="managed",
                attributes={"vpc_id": "vpc-aaa", "cidr_block": "10.20.2.0/24"},
                observed_run_id=run_id,
            )
            .returning(columns.id)
        ).scalar_one()
    return str(item)


def test_a_subnet_modify_cannot_overlap_from_either_origin(app_engine: Engine, tmp_path: Path) -> None:
    project, target = _setup(app_engine)
    item = _managed_subnet(app_engine, project, target)
    overlap = _body(target, "aws_subnet", {"cidr_block": "10.20.2.128/25"})
    overlap |= {"operation": "modify", "existing_item_id": item}

    with _client(tmp_path, app_engine, project["login"]) as client:
        url = f"/api/v1/projects/{project['slug']}/requests"
        refused = client.post(url, json=overlap, headers=_headers())
        assert refused.status_code == 400 and "cidr: Overlaps" in refused.json()["detail"]
        with pytest.raises(ToolError, match="cidr: Overlaps"):
            _cursor_create(_cursor(app_engine, tmp_path, project), project, overlap)
        assert _stored(app_engine, project) == (0, 0)
        moved = client.post(
            url, json=overlap | {"configuration": {"cidr_block": "10.20.4.0/24"}}, headers=_headers()
        )

    assert moved.status_code == 201, moved.text


def test_a_security_group_modify_without_the_rule_fields_is_refused(
    app_engine: Engine, tmp_path: Path
) -> None:
    project, target = _setup(app_engine)
    item = _managed_group(app_engine, project, target)
    partial = _body(target, "aws_security_group", {"vpc_id": "vpc-aaa", "cidr": "10.20.0.0/16"})
    partial |= {"operation": "modify", "existing_item_id": item}

    with _client(tmp_path, app_engine, project["login"]) as client:
        url = f"/api/v1/projects/{project['slug']}/requests"
        refused = client.post(url, json=partial, headers=_headers())
        with pytest.raises(ToolError, match="configuration refused"):
            _cursor_create(_cursor(app_engine, tmp_path, project), project, partial)

    assert refused.status_code == 400 and refused.json()["detail"].startswith("configuration refused: ")
    assert _stored(app_engine, project) == (0, 0)


def _active_stack(engine: Engine, project: dict[str, Any], target: dict[str, Any], source_dir: str) -> Any:
    with engine.begin() as conn:
        connection_id = conn.execute(
            insert(repository_connections)
            .values(
                project_id=project["id"],
                label=f"repo-{uid()}",
                repo_ref="example-org/terraform-stacks",
                status="active",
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
                status="active",
            )
            .returning(stacks.c.id)
        ).scalar_one()


def _stack_id_of(engine: Engine, code: str) -> Any:
    with engine.connect() as conn:
        return conn.execute(select(requests.c.stack_id).where(requests.c.code == code)).scalar_one()


def test_create_stores_the_matching_active_stack_and_replay_keeps_it(
    app_engine: Engine, tmp_path: Path
) -> None:
    project, target = _setup(app_engine)
    stack_id = _active_stack(app_engine, project, target, "stacks/network")
    body = _body(target, "aws_subnet", SUBNET)
    key = _headers()

    with _client(tmp_path, app_engine, project["login"]) as client:
        url = f"/api/v1/projects/{project['slug']}/requests"
        created = client.post(url, json=body, headers=key)
        replay = client.post(url, json=body, headers=key)

    assert created.status_code == 201, created.text
    stored = _stack_id_of(app_engine, created.json()["code"])
    assert stored is not None, "create_request left requests.stack_id NULL"
    assert stored == stack_id
    assert replay.status_code == 200
    assert replay.json()["code"] == created.json()["code"]
    assert _stack_id_of(app_engine, replay.json()["code"]) == stack_id

    # F.4: one open request per stack. Close the dashboard request before the Cursor create.
    with app_engine.begin() as conn:
        conn.execute(update(requests).where(requests.c.code == created.json()["code"]).values(state="Rejected"))

    cursor = _cursor_create(
        _cursor(app_engine, tmp_path, project),
        project,
        _body(target, "aws_subnet", SUBNET | {"cidr_block": "10.20.4.0/24"}),
    )
    assert _stack_id_of(app_engine, cursor["code"]) == stack_id
