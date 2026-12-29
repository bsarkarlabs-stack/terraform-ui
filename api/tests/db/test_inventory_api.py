"""Inventory and discovery runs over HTTP on real PostgreSQL 16 (phase 02d, D.5): T-D5-01 a foreign project is 404,
T-D5-02 the same Idempotency-Key starts one run, T-D5-03 a viewer (and other roles that may not start a run) cannot
start one. Each test uses a fresh project, fresh users and fresh targets (tests/db/stage_b_support).

No real AWS call: the collector is either the default (no read role is approved, so the run fails with a code) or a
stub that returns a fixed AwsDiscoveryResult.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, insert, select

from app.config import AppSettings
from app.db.inventory import discovery_runs, inventory_items
from app.db.schema import audit_events, aws_accounts, projects, targets
from app.integrations.aws_discovery import AwsDiscoveryResult, CollectorOutcome, DiscoveredItem
from app.main import create_app
from app.settings import McpSettings
from tests.db.helpers import uid
from tests.db.stage_b_support import make_project, make_target, make_user


def _client(tmp_path: Path, engine: Engine, login: str) -> TestClient:
    mcp = McpSettings(
        token=None,
        projects=frozenset(),
        work_dir=tmp_path,
        source_repo=None,
        lease_ttl=timedelta(minutes=15),
        seed_demo=False,
    )
    settings = AppSettings(
        app_env="local",
        database_url=None,
        auth_mode="local_test",
        dev_user_login=login,
        heartbeat_timeout=timedelta(seconds=120),
        sweep_interval=timedelta(seconds=15),
    )
    return TestClient(create_app(mcp, app_settings=settings, engine=engine))


def _connected_target(engine: Engine, project: dict[str, Any]) -> dict[str, Any]:
    """A target with an AWS account connection (references only) and a real region label."""
    key = f"uat-{uid()}"
    with engine.begin() as conn:
        account_id = conn.execute(
            insert(aws_accounts)
            .values(
                project_id=project["id"],
                label=f"acct-{uid()}",
                environment="uat",
                account_ref=f"ref-{uid()}",
                read_role_ref="sbe-discovery-read",
            )
            .returning(aws_accounts.c.id)
        ).scalar_one()
        target_id = conn.execute(
            insert(targets)
            .values(
                project_id=project["id"],
                key=key,
                label="UAT",
                environment="uat",
                region_label="us-east-1",
                aws_account_id=account_id,
            )
            .returning(targets.c.id)
        ).scalar_one()
    return {"id": uuid.UUID(str(target_id)), "key": key}


def _foreign_item(engine: Engine, project: dict[str, Any], target: dict[str, Any]) -> uuid.UUID:
    """A finished run and one item in `project`, written directly (not through the API)."""
    now = datetime.now(UTC)
    with engine.begin() as conn:
        run_id = conn.execute(
            insert(discovery_runs)
            .values(
                project_id=project["id"],
                target_id=target["id"],
                account_ref="ref-foreign",
                region="us-east-1",
                kind="aws",
                status="succeeded",
                idempotency_key=f"seed-{uid()}",
                requested_by="seed",
                item_count=1,
                finished_at=now,
            )
            .returning(discovery_runs.c.id)
        ).scalar_one()
        item_id = conn.execute(
            insert(inventory_items)
            .values(
                project_id=project["id"],
                target_id=target["id"],
                account_ref="ref-foreign",
                region="us-east-1",
                resource_type="subnet",
                identifier=f"subnet-{uid()}",
                source_status="not_run",
                deployment_status="deployed",
                ownership_status="unknown",
                observed_run_id=run_id,
            )
            .returning(inventory_items.c.id)
        ).scalar_one()
    return uuid.UUID(str(item_id))


def _project_id(engine: Engine, slug: str) -> uuid.UUID:
    with engine.connect() as conn:
        return uuid.UUID(str(conn.execute(select(projects.c.id).where(projects.c.slug == slug)).scalar_one()))


def _run_rows(engine: Engine, project_id: uuid.UUID) -> list[Any]:
    with engine.connect() as conn:
        return list(conn.execute(select(discovery_runs).where(discovery_runs.c.project_id == project_id)).all())


def _actions(engine: Engine, project_id: uuid.UUID) -> list[str]:
    with engine.connect() as conn:
        rows = conn.execute(
            select(audit_events.c.action).where(audit_events.c.project_id == project_id).order_by(audit_events.c.id)
        ).all()
    return [row.action for row in rows]


# --- T-D5-01: a foreign project is 404 on every inventory route ---------------------------------------------------


def test_T_D5_01_a_foreign_project_is_404_on_every_inventory_route(app_engine: Engine, tmp_path: Path) -> None:
    mine = make_project(app_engine)
    other = make_project(app_engine)
    requester = make_user(app_engine, mine, "requester")
    other_target = _connected_target(app_engine, other)
    other_item = _foreign_item(app_engine, other, other_target)
    client = _client(tmp_path, app_engine, requester["login"])
    foreign = f"/api/v1/projects/{other['slug']}"

    assert client.get(f"{foreign}/inventory").status_code == 404
    assert client.get(f"{foreign}/inventory/{other_item}").status_code == 404
    assert client.get(f"{foreign}/discovery/runs").status_code == 404
    other_project_id = _project_id(app_engine, other["slug"])
    runs_before = len(_run_rows(app_engine, other_project_id))
    started = client.post(
        f"{foreign}/discovery/runs", json={"target": other_target["key"]}, headers={"Idempotency-Key": f"idem-{uid()}"}
    )
    assert started.status_code == 404
    assert len(_run_rows(app_engine, other_project_id)) == runs_before, "a refused start must not create a run"

    # An item id from another project is not visible through my project either.
    mine_url = f"/api/v1/projects/{mine['slug']}"
    assert client.get(f"{mine_url}/inventory/{other_item}").status_code == 404
    assert client.get(f"{mine_url}/inventory?target={other_target['key']}").status_code == 404
    assert client.get(f"{mine_url}/inventory").json() == {"items": []}


# --- T-D5-02: the same Idempotency-Key starts one run ---------------------------------------------------------------


def test_T_D5_02_the_same_idempotency_key_starts_one_run_and_a_different_target_conflicts(
    app_engine: Engine, tmp_path: Path
) -> None:
    project = make_project(app_engine)
    requester = make_user(app_engine, project, "requester")
    target = _connected_target(app_engine, project)
    other_target = _connected_target(app_engine, project)
    client = _client(tmp_path, app_engine, requester["login"])
    url = f"/api/v1/projects/{project['slug']}/discovery/runs"
    headers = {"Idempotency-Key": f"idem-{uid()}"}

    missing_key = client.post(url, json={"target": target["key"]})
    assert missing_key.status_code == 400

    first = client.post(url, json={"target": target["key"]}, headers=headers)
    assert first.status_code == 202
    assert first.json()["target"] == target["key"]
    replay = client.post(url, json={"target": target["key"]}, headers=headers)
    assert replay.status_code == 200
    assert replay.json()["id"] == first.json()["id"]

    other = client.post(url, json={"target": other_target["key"]}, headers=headers)
    assert other.status_code == 409

    project_uuid = project["id"]
    runs = _run_rows(app_engine, project_uuid)
    assert len(runs) == 1
    assert _actions(app_engine, project_uuid).count("discovery.run.start") == 1
    # No read role is approved in this stage, so the background run ends with a code and no items.
    listed = client.get(url).json()["runs"]
    assert [(r["status"], r["error_code"], r["item_count"]) for r in listed] == [("failed", "NotConfigured", 0)]


# --- T-D5-03: a viewer cannot start a run ---------------------------------------------------------------------------


@pytest.mark.parametrize("role", ["viewer", "auditor", "approver"])
def test_T_D5_03_roles_other_than_admin_or_requester_cannot_start_a_run(
    app_engine: Engine, tmp_path: Path, role: str
) -> None:
    project = make_project(app_engine)
    member = make_user(app_engine, project, role)
    target = _connected_target(app_engine, project)
    client = _client(tmp_path, app_engine, member["login"])

    response = client.post(
        f"/api/v1/projects/{project['slug']}/discovery/runs",
        json={"target": target["key"]},
        headers={"Idempotency-Key": f"idem-{uid()}"},
    )
    assert response.status_code == 403
    assert _run_rows(app_engine, project["id"]) == []
    assert "access.denied" in _actions(app_engine, project["id"])
    assert "discovery.run.start" not in _actions(app_engine, project["id"])


def test_m4_a_hidden_and_an_unknown_target_get_the_same_run_answer(app_engine: Engine, tmp_path: Path) -> None:
    """M4: a restricted target the requester is not on is hidden, so the run start answers exactly as it does for an
    unknown key (404, same body), and no run is created."""
    project = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    requester = make_user(app_engine, project, "requester")
    hidden = make_target(app_engine, project, restricted_to=[(admin, "requester")])
    client = _client(tmp_path, app_engine, requester["login"])
    url = f"/api/v1/projects/{project['slug']}/discovery/runs"

    hidden_answer = client.post(url, json={"target": hidden["key"]}, headers={"Idempotency-Key": f"idem-{uid()}"})
    unknown_answer = client.post(url, json={"target": "no-such-target"}, headers={"Idempotency-Key": f"idem-{uid()}"})
    assert hidden_answer.status_code == unknown_answer.status_code == 404
    assert hidden_answer.json() == unknown_answer.json() == {"detail": "not found"}
    assert _run_rows(app_engine, project["id"]) == []


def test_T_D5_03_an_admin_may_start_a_run(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    target = _connected_target(app_engine, project)
    response = _client(tmp_path, app_engine, admin["login"]).post(
        f"/api/v1/projects/{project['slug']}/discovery/runs",
        json={"target": target["key"]},
        headers={"Idempotency-Key": f"idem-{uid()}"},
    )
    assert response.status_code == 202


# --- Stub collector: the three status fields are stored and read back; an unknown owner is never unmanaged ----------


def test_items_store_the_three_status_fields_and_never_claim_unmanaged_without_source_evidence(
    app_engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = make_project(app_engine)
    requester = make_user(app_engine, project, "requester")
    target = _connected_target(app_engine, project)
    subnet_id = f"subnet-{uid()}"

    def stub(read_role_ref: str | None, region: str) -> AwsDiscoveryResult:
        assert read_role_ref == "sbe-discovery-read"
        assert region == "us-east-1"
        item = DiscoveredItem("subnet", subnet_id, "sbe-private-a", "unverified", {"cidr_block": "10.20.1.0/24"})
        return AwsDiscoveryResult(
            status="partial",
            error_code="AccessDenied",
            items=(item,),
            outcomes=(
                CollectorOutcome("subnet", True, 1, 0, None),
                CollectorOutcome("vpc", False, 0, 0, "AccessDenied"),
            ),
        )

    monkeypatch.setattr("app.services.inventory.collect_aws", stub)
    client = _client(tmp_path, app_engine, requester["login"])
    base = f"/api/v1/projects/{project['slug']}"
    started = client.post(
        f"{base}/discovery/runs", json={"target": target["key"]}, headers={"Idempotency-Key": f"idem-{uid()}"}
    )
    assert started.status_code == 202

    runs = client.get(f"{base}/discovery/runs").json()["runs"]
    assert [(r["status"], r["error_code"], r["item_count"]) for r in runs] == [("partial", "AccessDenied", 1)]

    items = client.get(f"{base}/inventory").json()["items"]
    assert len(items) == 1
    item = items[0]
    assert item["identifier"] == subnet_id
    assert item["attributes"] == {"cidr_block": "10.20.1.0/24"}
    assert item["source_status"] == "not_run"
    # DEF-10: the observing run is partial, so the stored deployed value is not shown as deployed.
    assert item["deployment_status"] == "not_verified"
    assert item["deployment_reason"] == "run_not_succeeded"
    # No Terraform source was read, so ownership is unknown, never unmanaged (D.4 rule 4).
    assert item["ownership_status"] == "unknown"
    assert client.get(f"{base}/inventory/{item['id']}").json()["ownership_status"] == "unknown"
    assert client.get(f"{base}/inventory?ownership_status=unmanaged").json() == {"items": []}
