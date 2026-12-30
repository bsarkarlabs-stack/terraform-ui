"""Subnet and security-group form requests and inventory-backed VPC facts (A02, D03, T-A02, T-D03)."""

from __future__ import annotations

import uuid
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, func, insert, select

from app.db.inventory import discovery_runs, inventory_items
from app.db.schema import requests
from tests.db.stage_b_support import make_project, make_target, make_user
from tests.db.test_subnet_api import GOOD, _client, _target


def _seed(engine: Engine, project: dict[str, Any], target_id: uuid.UUID, suffix: str, cidr: str) -> None:
    """A succeeded discovery run with one VPC, one subnet, one route table and one security group."""
    vpc = f"vpc-{suffix}"
    with engine.begin() as conn:
        run_id = conn.execute(
            insert(discovery_runs)
            .values(
                project_id=project["id"],
                target_id=target_id,
                account_ref="ref-test",
                region="mock-region",
                kind="aws",
                status="succeeded",
                idempotency_key=f"seed-{uuid.uuid4().hex}",
                requested_by="seed",
                item_count=4,
                finished_at=datetime.now(UTC),
            )
            .returning(discovery_runs.c.id)
        ).scalar_one()
        items = [
            ("vpc", vpc, {"cidr_block": f"{cidr}.0.0/16"}),
            (
                "subnet",
                f"subnet-{suffix}",
                {"vpc_id": vpc, "cidr_block": f"{cidr}.2.0/24", "availability_zone": "az-a"},
            ),
            ("route_table", f"rtb-{suffix}", {"vpc_id": vpc}),
            ("security_group", f"sg-{suffix}", {"vpc_id": vpc}),
        ]
        for resource_type, identifier, attributes in items:
            conn.execute(
                insert(inventory_items).values(
                    project_id=project["id"],
                    target_id=target_id,
                    account_ref="ref-test",
                    region="mock-region",
                    resource_type=resource_type,
                    identifier=identifier,
                    source_status="ok",
                    deployment_status="deployed",
                    ownership_status="unmanaged",
                    attributes=attributes,
                    observed_run_id=run_id,
                )
            )


def _setup(engine: Engine, tmp_path: Path) -> tuple[Any, str, dict[str, Any], dict[str, Any]]:
    project = make_project(engine)
    member = make_user(engine, project, "requester")
    first = make_target(engine, project)
    second = make_target(engine, project)
    _seed(engine, project, first["id"], "aaa", "10.20")
    _seed(engine, project, second["id"], "bbb", "10.30")
    client = _client(tmp_path, engine, member["login"])
    return client, f"/api/v1/projects/{project['slug']}", first, project


def _count(engine: Engine, project: dict[str, Any]) -> int:
    with engine.connect() as conn:
        return conn.execute(
            select(func.count()).select_from(requests).where(requests.c.project_id == project["id"])
        ).scalar_one()


def _subnet(target_key: str, **changes: str) -> dict[str, str]:
    return {
        "target_key": target_key,
        "vpc_id": "vpc-aaa",
        "subnet_name": "app-private-a",
        "cidr": "10.20.3.0/24",
        "az": "az-a",
        "route_table_id": "rtb-aaa",
        "summary": "Add a private subnet",
    } | changes


def test_vpcs_come_from_the_targets_inventory_only(app_engine: Engine, tmp_path: Path) -> None:
    client, base, target, _ = _setup(app_engine, tmp_path)
    body = client.get(f"{base}/targets/{target['key']}/vpcs").json()
    assert [v["id"] for v in body] == ["vpc-aaa"]
    assert body[0]["azs"] == ["az-a"]
    assert body[0]["route_tables"] == ["rtb-aaa"]
    assert body[0]["subnets"] == [{"name": "subnet-aaa", "cidr": "10.20.2.0/24"}]


def test_subnet_request_is_stored_once_and_replayed(app_engine: Engine, tmp_path: Path) -> None:
    client, base, target, project = _setup(app_engine, tmp_path)
    key = {"Idempotency-Key": f"key-{uuid.uuid4().hex}"}
    created = client.post(f"{base}/subnets/requests", json=_subnet(target["key"]), headers=key)
    assert created.status_code == 201, created.text
    replay = client.post(f"{base}/subnets/requests", json=_subnet(target["key"]), headers=key)
    assert replay.status_code == 200
    assert replay.json()["code"] == created.json()["code"]
    assert _count(app_engine, project) == 1
    detail = client.get(f"{base}/requests/{created.json()['code']}").json()
    assert detail["configuration"] == {
        "vpc_id": "vpc-aaa",
        "subnet_name": "app-private-a",
        "cidr_block": "10.20.3.0/24",
        "availability_zone": "az-a",
        "route_table_id": "rtb-aaa",
    }


def test_invalid_subnet_requests_store_nothing(app_engine: Engine, tmp_path: Path) -> None:
    client, base, target, project = _setup(app_engine, tmp_path)
    cases = [
        ({"cidr": "10.20.2.128/25"}, 400, "cidr"),  # overlap
        ({"cidr": "10.30.3.0/24"}, 400, "cidr"),  # outside the VPC
        ({"route_table_id": "rtb-bbb"}, 400, "route_table_id"),  # another VPC's route table
        ({"vpc_id": "vpc-bbb"}, 404, None),  # a VPC of the other target
    ]
    for changes, status, field in cases:
        response = client.post(
            f"{base}/subnets/requests",
            json=_subnet(target["key"], **changes),
            headers={"Idempotency-Key": f"key-{uuid.uuid4().hex}"},
        )
        assert response.status_code == status, changes
        if field:
            assert field in response.json()["errors"]
    secret = client.post(
        f"{base}/subnets/requests",
        json=_subnet(target["key"], summary="password=hunter2-hunter2"),
        headers={"Idempotency-Key": f"key-{uuid.uuid4().hex}"},
    )
    assert secret.status_code == 400
    assert "hunter2" not in secret.text
    assert _count(app_engine, project) == 0


def test_mock_fixture_still_serves_a_target_without_inventory(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    member = make_user(app_engine, project, "requester")
    _target(app_engine, project, "unified-uat")
    client = _client(tmp_path, app_engine, member["login"])
    created = client.post(
        f"/api/v1/projects/{project['slug']}/subnets/requests",
        json=GOOD | {"summary": "Mock fixture subnet"},
        headers={"Idempotency-Key": f"key-{uuid.uuid4().hex}"},
    )
    assert created.status_code == 201, created.text


def test_form_route_applies_the_mock_vpc_when_app_env_is_test(app_engine: Engine, tmp_path: Path) -> None:
    """Automated tests run as APP_ENV=test. The form route must still offer the local mock VPC."""
    project = make_project(app_engine)
    member = make_user(app_engine, project, "requester")
    _target(app_engine, project, "unified-uat")
    client = _client(tmp_path, app_engine, member["login"])
    client.app.state.app_settings = replace(client.app.state.app_settings, app_env="test")
    listed = client.get(f"/api/v1/projects/{project['slug']}/targets/unified-uat/vpcs")
    created = client.post(
        f"/api/v1/projects/{project['slug']}/subnets/requests",
        json=GOOD | {"summary": "Mock fixture subnet"},
        headers={"Idempotency-Key": f"key-{uuid.uuid4().hex}"},
    )
    assert listed.status_code == 200, listed.text
    assert [vpc["id"] for vpc in listed.json()] == ["vpc-mock-01"]
    assert created.status_code == 201, created.text


def _group(target_key: str, **changes: Any) -> dict[str, Any]:
    return {
        "target_key": target_key,
        "vpc_id": "vpc-aaa",
        "group_name": "app-web",
        "direction": "ingress",
        "protocol": "tcp",
        "from_port": 443,
        "to_port": 443,
        "cidr": "10.20.0.0/16",
        "affected_consumers": "web service",
        "summary": "Add a web security group",
    } | changes


def test_security_group_request_and_refusals(app_engine: Engine, tmp_path: Path) -> None:
    client, base, target, project = _setup(app_engine, tmp_path)
    key = target["key"]
    for changes, field in [
        ({"cidr": "0.0.0.0/0"}, "cidr"),
        ({"protocol": "all", "from_port": None, "to_port": None}, "protocol"),
        ({"cidr": None, "source_group_id": "sg-bbb"}, "source_group_id"),
        ({"affected_consumers": ""}, "affected_consumers"),
    ]:
        response = client.post(
            f"{base}/security-groups/requests",
            json=_group(key, **changes),
            headers={"Idempotency-Key": f"key-{uuid.uuid4().hex}"},
        )
        assert response.status_code == 400, changes
        assert field in response.json()["errors"]
    assert _count(app_engine, project) == 0
    assert client.get(f"{base}/targets/{key}/vpcs/vpc-aaa/security-groups").json() == ["sg-aaa"]
    created = client.post(
        f"{base}/security-groups/requests",
        json=_group(key, cidr=None, source_group_id="sg-aaa"),
        headers={"Idempotency-Key": f"key-{uuid.uuid4().hex}"},
    )
    assert created.status_code == 201, created.text
    assert created.json()["resource_type"] == "aws_security_group"
