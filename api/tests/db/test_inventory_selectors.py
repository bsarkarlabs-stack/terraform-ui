"""Dynamic form selectors on real PostgreSQL 16 (phase 02d, D.6): T-D6-01 values come only from inventory items of the
requested target, T-D6-02 unverified and not_deployed items are not offered, T-D6-03 a wrong target is refused (404).

Items are written directly with Core inserts, because the selector reads the inventory and nothing else.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, insert

from app.db.inventory import discovery_runs, inventory_items
from app.db.schema import targets
from tests.db.helpers import uid
from tests.db.stage_b_support import make_project, make_user
from tests.db.test_inventory_api import _client, _connected_target


def _run(engine: Engine, project: dict[str, Any], target: dict[str, Any]) -> uuid.UUID:
    with engine.begin() as conn:
        run_id = conn.execute(
            insert(discovery_runs)
            .values(
                project_id=project["id"],
                target_id=target["id"],
                account_ref="ref-selector",
                region="us-east-1",
                kind="aws",
                status="succeeded",
                idempotency_key=f"seed-{uid()}",
                requested_by="seed",
                finished_at=datetime.now(UTC),
            )
            .returning(discovery_runs.c.id)
        ).scalar_one()
    return uuid.UUID(str(run_id))


def _item(
    engine: Engine,
    project: dict[str, Any],
    target: dict[str, Any],
    run_id: uuid.UUID,
    resource_type: str,
    *,
    name: str | None = None,
    deployment: str = "deployed",
    ownership: str = "managed",
    source: str = "ok",
) -> str:
    identifier = f"{resource_type}-{uid()}"
    with engine.begin() as conn:
        conn.execute(
            insert(inventory_items).values(
                project_id=project["id"],
                target_id=target["id"],
                account_ref="ref-selector",
                region="us-east-1",
                resource_type=resource_type,
                identifier=identifier,
                name=name,
                source_status=source,
                deployment_status=deployment,
                ownership_status=ownership,
                # DEF-10: a managed item is Git-defined (stack and address), so it is verified for the selector.
                stack="stacks/network" if ownership == "managed" else None,
                terraform_address=f"aws_{resource_type}.sel" if ownership == "managed" else None,
                observed_run_id=run_id,
            )
        )
    return identifier


def _values(client: Any, project: dict[str, Any], target_key: str, kind: str) -> list[dict[str, Any]]:
    response = client.get(f"/api/v1/projects/{project['slug']}/targets/{target_key}/selectors/{kind}")
    assert response.status_code == 200, response.text
    return list(response.json()["options"])


# --- T-D6-01: values come only from inventory items of this target -------------------------------------------------


def test_T_D6_01_selector_values_come_only_from_this_targets_inventory_and_carry_labels(
    app_engine: Engine, tmp_path: Path
) -> None:
    project = make_project(app_engine)
    requester = make_user(app_engine, project, "requester")
    target = _connected_target(app_engine, project)
    other = _connected_target(app_engine, project)
    run = _run(app_engine, project, target)
    other_run = _run(app_engine, project, other)
    subnet = _item(app_engine, project, target, run, "subnet", name="sbe-private-a")
    unnamed_subnet = _item(app_engine, project, target, run, "subnet")
    ami = _item(app_engine, project, target, run, "ami", name="sbe-app-2026", ownership="unmanaged")
    _item(app_engine, project, target, run, "vpc", name="sbe-net")
    _item(app_engine, project, other, other_run, "subnet", name="other-target-subnet")

    client = _client(tmp_path, app_engine, requester["login"])
    subnets = _values(client, project, target["key"], "subnet")
    assert sorted(option["value"] for option in subnets) == sorted([subnet, unnamed_subnet])
    labelled = {option["value"]: option["label"] for option in subnets}
    assert labelled[subnet] == f"sbe-private-a ({subnet})"
    assert labelled[unnamed_subnet] == unnamed_subnet
    assert all(option["ownership_status"] == "managed" for option in subnets)

    amis = _values(client, project, target["key"], "ami")
    assert [(o["value"], o["ownership_status"]) for o in amis] == [(ami, "unmanaged")]
    assert _values(client, project, target["key"], "security_group") == []
    assert all(option["value"] != "other-target-subnet" for option in subnets)


# --- T-D6-02: unverified and not_deployed items are not offered for create -------------------------------------------


def test_T_D6_02_items_that_are_not_verified_or_not_deployed_are_not_offered(
    app_engine: Engine, tmp_path: Path
) -> None:
    project = make_project(app_engine)
    requester = make_user(app_engine, project, "requester")
    target = _connected_target(app_engine, project)
    run = _run(app_engine, project, target)
    offered = _item(app_engine, project, target, run, "subnet", name="sbe-good")
    _item(app_engine, project, target, run, "subnet", name="not-verified", deployment="not_verified")
    _item(app_engine, project, target, run, "subnet", name="not-deployed", deployment="not_deployed")
    _item(app_engine, project, target, run, "subnet", name="pending", deployment="pending", ownership="pending")
    _item(app_engine, project, target, run, "subnet", name="unknown-owner", ownership="unknown")
    _item(app_engine, project, target, run, "subnet", name="unverified-owner", ownership="not_verified")
    _item(app_engine, project, target, run, "subnet", name="unknown-deploy", deployment="unknown")

    client = _client(tmp_path, app_engine, requester["login"])
    options = _values(client, project, target["key"], "subnet")
    assert [option["value"] for option in options] == [offered]


# --- T-D6-03: a wrong target is refused ------------------------------------------------------------------------------


def test_T_D6_03_a_wrong_target_is_404_and_a_foreign_target_key_is_not_a_hint(
    app_engine: Engine, tmp_path: Path
) -> None:
    project = make_project(app_engine)
    other_project = make_project(app_engine)
    requester = make_user(app_engine, project, "requester")
    target = _connected_target(app_engine, project)
    foreign_target = _connected_target(app_engine, other_project)
    run = _run(app_engine, project, target)
    _item(app_engine, project, target, run, "subnet", name="sbe-good")
    client = _client(tmp_path, app_engine, requester["login"])
    base = f"/api/v1/projects/{project['slug']}/targets"

    assert client.get(f"{base}/no-such-target/selectors/subnet").status_code == 404
    assert client.get(f"{base}/{foreign_target['key']}/selectors/subnet").status_code == 404
    unknown_kind = client.get(f"{base}/{target['key']}/selectors/not-a-kind")
    assert unknown_kind.status_code == 400
    assert client.get(f"{base}/{target['key']}/selectors/subnet").status_code == 200


@pytest.mark.parametrize("kind", ["ami", "vpc", "subnet", "security_group", "route_table", "instance_profile"])
def test_T_D6_01_every_selector_kind_is_served(app_engine: Engine, tmp_path: Path, kind: str) -> None:
    project = make_project(app_engine)
    requester = make_user(app_engine, project, "requester")
    target = _connected_target(app_engine, project)
    client = _client(tmp_path, app_engine, requester["login"])
    response = client.get(f"/api/v1/projects/{project['slug']}/targets/{target['key']}/selectors/{kind}")
    assert response.status_code == 200
    assert response.json() == {"kind": kind, "target": target["key"], "options": []}


def test_F1_local_vpc_selector_offers_the_catalog_mock_vpc_when_inventory_has_none(
    app_engine: Engine, tmp_path: Path
) -> None:
    """F1: New change reads selectors/vpc. In local, that list must include the same mock VPC /vpcs returns."""
    project = make_project(app_engine)
    requester = make_user(app_engine, project, "requester")
    with app_engine.begin() as conn:
        conn.execute(
            insert(targets).values(
                project_id=project["id"],
                key="unified-uat",
                label="Unified UAT",
                environment="uat",
                region_label="mock-region",
            )
        )
    client = _client(tmp_path, app_engine, requester["login"])
    base = f"/api/v1/projects/{project['slug']}/targets/unified-uat"
    vpcs = client.get(f"{base}/vpcs")
    selectors = client.get(f"{base}/selectors/vpc")
    assert vpcs.status_code == 200, vpcs.text
    assert [row["id"] for row in vpcs.json()] == ["vpc-mock-01"]
    assert selectors.status_code == 200, selectors.text
    options = selectors.json()["options"]
    assert options, "selectors/vpc must offer the VPCs the catalog can use"
    values = [option["value"] for option in options]
    assert "vpc-mock-01" in values
    labelled = next(option for option in options if option["value"] == "vpc-mock-01")
    assert "mock" in labelled["label"].lower()
