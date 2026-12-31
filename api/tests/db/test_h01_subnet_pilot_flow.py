"""Stage H, H01 end to end on real PostgreSQL: subnet form routes, pilot plan and the persisted request.

The pilot plan route answers 404 while the subnet_pilot flag is off. The validate and create routes keep working in
both states. With the flag on, the plan is one aws_subnet addition, and the created request is one row in requests.
Requires PostgreSQL 16 (tests/db). Not run on the host: the host blocks the regex DLL that app.main needs.
"""

from __future__ import annotations

import uuid
from datetime import timedelta
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import Engine, insert, select

from app.config import AppSettings
from app.db.schema import requests, targets
from app.main import create_app
from app.settings import McpSettings
from tests.db.stage_b_support import make_project, make_user

GOOD = {
    "target_key": "unified-uat",
    "vpc_id": "vpc-mock-01",
    "subnet_name": "pt-test-private-a",
    "cidr": "10.10.3.0/24",
    "az": "mock-az-a",
    "route_table_id": "rtb-mock-private",
}


def _client(tmp_path: Path, engine: Engine, login: str, *, pilot: bool) -> TestClient:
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
        features=frozenset({"subnet_pilot"}) if pilot else frozenset(),
    )
    return TestClient(create_app(mcp, app_settings=settings, engine=engine))


def _target(engine: Engine, project: dict[str, object], key: str) -> None:
    with engine.begin() as conn:
        conn.execute(
            insert(targets).values(
                project_id=project["id"], key=key, label=key, environment="uat", region_label="mock-region"
            )
        )


def test_pilot_plan_is_off_by_default_and_the_existing_routes_still_work(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    member = make_user(app_engine, project, "requester")
    _target(app_engine, project, "unified-uat")
    client = _client(tmp_path, app_engine, member["login"], pilot=False)
    base = f"/api/v1/projects/{project['slug']}/subnets"

    assert client.post(f"{base}/pilot/plan", json=GOOD).status_code == 404
    assert client.post(f"{base}/validate", json=GOOD).json() == {"valid": True, "errors": {}}


def test_pilot_on_plans_one_addition_then_creates_one_persisted_request(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    member = make_user(app_engine, project, "requester")
    _target(app_engine, project, "unified-uat")
    client = _client(tmp_path, app_engine, member["login"], pilot=True)
    base = f"/api/v1/projects/{project['slug']}/subnets"

    plan = client.post(f"{base}/pilot/plan", json=GOOD)
    assert plan.status_code == 200, plan.text
    body = plan.json()
    assert body["valid"] is True
    assert body["plan"] == {
        "resource_type": "aws_subnet",
        "additions": 1,
        "replacements": 0,
        "updates": 0,
        "destroys": 0,
        "summary": "1 addition: aws_subnet. 0 replacements, 0 updates, 0 destroys.",
    }

    refused = client.post(f"{base}/pilot/plan", json=GOOD | {"cidr": "10.11.0.0/24"})
    assert refused.status_code == 400
    assert refused.json()["plan"] is None and "cidr" in refused.json()["errors"]

    created = client.post(
        f"{base}/requests",
        json=GOOD | {"summary": "Pilot private subnet"},
        headers={"Idempotency-Key": f"key-{uuid.uuid4().hex}"},
    )
    assert created.status_code == 201, created.text
    with app_engine.connect() as conn:
        rows = conn.execute(
            select(requests.c.operation, requests.c.resource_type).where(requests.c.project_id == project["id"])
        ).all()
    assert [(r.operation, r.resource_type) for r in rows] == [("create", "aws_subnet")]
