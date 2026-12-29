"""Project-scoped subnet VPC lookup and validation on real PostgreSQL (C9-1, B.2, isolation).

The registry is mock data, keyed by target key. A project target uses the same key to find its registry VPCs.
"""

from __future__ import annotations

import uuid
from datetime import timedelta
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import Engine, insert

from app.config import AppSettings
from app.db.schema import target_memberships, targets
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


def _target(engine: Engine, project: dict[str, object], key: str) -> uuid.UUID:
    with engine.begin() as conn:
        row = conn.execute(
            insert(targets)
            .values(project_id=project["id"], key=key, label=key, environment="uat", region_label="mock-region")
            .returning(targets.c.id)
        ).one()
    return row.id


def test_t_c9_01_vpcs_come_from_the_registry_for_a_project_target(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    member = make_user(app_engine, project, "requester")
    _target(app_engine, project, "unified-uat")
    response = _client(tmp_path, app_engine, member["login"]).get(
        f"/api/v1/projects/{project['slug']}/targets/unified-uat/vpcs"
    )
    assert response.status_code == 200
    assert response.json()[0]["id"] == "vpc-mock-01"


def test_t_c9_02_a_target_without_registry_data_lists_no_vpcs(app_engine: Engine, tmp_path: Path) -> None:
    # Only the UAT registry target has a VPC; a second project target must not inherit another target's VPCs.
    project = make_project(app_engine)
    member = make_user(app_engine, project, "requester")
    _target(app_engine, project, "client-staging")
    response = _client(tmp_path, app_engine, member["login"]).get(
        f"/api/v1/projects/{project['slug']}/targets/client-staging/vpcs"
    )
    assert response.status_code == 200
    assert response.json() == []


def test_t_c9_03_a_target_key_not_in_the_project_is_404(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    member = make_user(app_engine, project, "requester")
    response = _client(tmp_path, app_engine, member["login"]).get(
        f"/api/v1/projects/{project['slug']}/targets/nope/vpcs"
    )
    assert response.status_code == 404


def test_t_c9_04_another_projects_target_is_not_visible_here(app_engine: Engine, tmp_path: Path) -> None:
    mine = make_project(app_engine)
    other = make_project(app_engine)
    member = make_user(app_engine, mine, "requester")
    _target(app_engine, other, "unified-uat")  # the key exists, but in the other project only
    client = _client(tmp_path, app_engine, member["login"])
    assert client.get(f"/api/v1/projects/{mine['slug']}/targets/unified-uat/vpcs").status_code == 404
    body = GOOD | {"target_key": "unified-uat"}
    assert client.post(f"/api/v1/projects/{mine['slug']}/subnets/validate", json=body).status_code == 404


def test_t_c9_05_a_restricted_target_is_hidden_from_members_without_it(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    member = make_user(app_engine, project, "requester")
    target_id = _target(app_engine, project, "unified-uat")
    other_user = make_user(app_engine, project, "requester")
    with app_engine.begin() as conn:
        conn.execute(
            insert(target_memberships).values(
                project_id=project["id"], target_id=target_id, user_id=other_user["id"], role="requester"
            )
        )
    response = _client(tmp_path, app_engine, member["login"]).get(
        f"/api/v1/projects/{project['slug']}/targets/unified-uat/vpcs"
    )
    assert response.status_code == 404


def test_t_c9_06_valid_subnet_returns_200_and_bad_input_returns_field_errors(
    app_engine: Engine, tmp_path: Path
) -> None:
    project = make_project(app_engine)
    member = make_user(app_engine, project, "requester")
    _target(app_engine, project, "unified-uat")
    client = _client(tmp_path, app_engine, member["login"])
    url = f"/api/v1/projects/{project['slug']}/subnets/validate"

    ok = client.post(url, json=GOOD)
    assert ok.status_code == 200
    assert ok.json() == {"valid": True, "errors": {}}

    bad_cidr = client.post(url, json=GOOD | {"cidr": "10.11.0.0/24"})
    assert bad_cidr.status_code == 400
    assert "cidr" in bad_cidr.json()["errors"]

    unknown_vpc = client.post(url, json=GOOD | {"vpc_id": "vpc-unknown"})
    assert unknown_vpc.status_code == 404


def test_t_c9_07_unknown_or_extra_fields_are_400_not_500(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    member = make_user(app_engine, project, "requester")
    _target(app_engine, project, "unified-uat")
    client = _client(tmp_path, app_engine, member["login"])
    url = f"/api/v1/projects/{project['slug']}/subnets/validate"
    assert client.post(url, json=GOOD | {"account_id": "123"}).status_code == 400
    assert client.post(url, json=GOOD | {"subnet_name": "x" * 500}).status_code == 400
    missing = {k: v for k, v in GOOD.items() if k != "cidr"}
    response = client.post(url, json=missing)
    assert response.status_code == 400
    assert "cidr" in response.json()["errors"]


def test_t_c9_08_anonymous_caller_gets_401(app_engine: Engine) -> None:
    anonymous = TestClient(create_app(engine=app_engine))
    assert anonymous.get("/api/v1/projects/any/targets/unified-uat/vpcs").status_code == 401
    assert anonymous.post("/api/v1/projects/any/subnets/validate", json=GOOD).status_code == 401
