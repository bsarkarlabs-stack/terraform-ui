"""B.3 persistent APIs on real PostgreSQL 16 (runtime role sbe_app): requests, history, idempotency, agent status,
connections, and the not-configured integration adapters."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, insert, text

from app.config import AppSettings
from app.db.schema import (
    agent_sessions,
    agents,
    aws_accounts,
    project_memberships,
    projects,
    repository_connections,
    targets,
)
from app.integrations.interfaces import (
    NotConfiguredApprovalGate,
    NotConfiguredAwsInventory,
    NotConfiguredError,
    NotConfiguredPlanReviewer,
    NotConfiguredWorkflowDispatcher,
)
from app.main import create_app
from app.settings import McpSettings
from tests.db.helpers import insert_user, uid

GOOD_BODY: dict[str, Any] = {
    "target_key": "unified-uat",
    "operation": "create",
    "resource_type": "aws_subnet",
    "summary": "Private subnet for the app tier",
    "configuration": {
        "vpc_id": "vpc-mock-01",
        "subnet_name": "app-private-a",
        "cidr_block": "10.10.3.0/24",
        "availability_zone": "mock-az-a",
        "route_table_id": "rtb-mock-private",
    },
}


def _mcp(tmp_path: Path) -> McpSettings:
    return McpSettings(
        token=None,
        projects=frozenset(),
        work_dir=tmp_path,
        source_repo=None,
        lease_ttl=timedelta(minutes=15),
        seed_demo=False,
    )


def _client(tmp_path: Path, engine: Engine, login: str) -> TestClient:
    settings = AppSettings(
        app_env="local",
        database_url=None,
        auth_mode="local_test",
        dev_user_login=login,
        heartbeat_timeout=timedelta(seconds=120),
        sweep_interval=timedelta(seconds=15),
    )
    return TestClient(create_app(_mcp(tmp_path), app_settings=settings, engine=engine))


def _project(engine: Engine, role: str | None) -> dict[str, Any]:
    """A fresh project with an active target. When role is given, one member with that role."""
    slug = f"proj-{uid()}"
    login = f"user-{uid()}"
    user_id = insert_user(login, "B3 user")
    with engine.begin() as conn:
        project_id = conn.execute(
            insert(projects).values(slug=slug, name="B3 test").returning(projects.c.id)
        ).scalar_one()
        if role is not None:
            conn.execute(insert(project_memberships).values(project_id=project_id, user_id=user_id, role=role))
        conn.execute(
            insert(targets).values(
                project_id=project_id,
                key="unified-uat",
                label="Unified UAT",
                environment="uat",
                region_label="mock-region",
            )
        )
    return {"slug": slug, "login": login, "project_id": project_id}


def _headers(name: str = "idem") -> dict[str, str]:
    return {"Idempotency-Key": f"{name}-{uid()}-key"}


def test_t_b3_01_create_list_and_detail_with_history(tmp_path: Path, app_engine: Engine) -> None:
    project = _project(app_engine, "requester")
    with _client(tmp_path, app_engine, project["login"]) as client:
        created = client.post(f"/api/v1/projects/{project['slug']}/requests", json=GOOD_BODY, headers=_headers())
        assert created.status_code == 201, created.text
        code = created.json()["code"]
        assert created.json()["state"] == "Pending"
        assert created.json()["origin"] == "dashboard"

        listed = client.get(f"/api/v1/projects/{project['slug']}/requests").json()
        assert [item["code"] for item in listed] == [code]

        detail = client.get(f"/api/v1/projects/{project['slug']}/requests/{code}").json()
    assert detail["history"][0]["to_state"] == "Pending"
    assert detail["history"][0]["actor_id"] == project["login"]
    # Stage C (C4-4): the detail shows the configuration the requester submitted. Secrets are refused on input,
    # so only references and plain values are ever stored. The lease token is never part of this response.
    assert detail["configuration"] == GOOD_BODY["configuration"]
    assert "lease_token" not in detail


def test_t_b3_02_idempotent_replay_returns_same_request_and_conflicts_on_changed_input(
    tmp_path: Path, app_engine: Engine
) -> None:
    project = _project(app_engine, "requester")
    key = {"Idempotency-Key": f"replay-{uid()}-key"}
    with _client(tmp_path, app_engine, project["login"]) as client:
        url = f"/api/v1/projects/{project['slug']}/requests"
        first = client.post(url, json=GOOD_BODY, headers=key)
        again = client.post(url, json=GOOD_BODY, headers=key)
        assert first.status_code == 201
        assert again.status_code == 200
        assert again.json()["code"] == first.json()["code"]

        changed = client.post(url, json=GOOD_BODY | {"summary": "A different summary"}, headers=key)
        assert changed.status_code == 409


def test_t_b3_03_identical_open_input_under_new_key_conflicts(tmp_path: Path, app_engine: Engine) -> None:
    project = _project(app_engine, "requester")
    with _client(tmp_path, app_engine, project["login"]) as client:
        url = f"/api/v1/projects/{project['slug']}/requests"
        assert client.post(url, json=GOOD_BODY, headers=_headers("first")).status_code == 201
        assert client.post(url, json=GOOD_BODY, headers=_headers("second")).status_code == 409


def test_t_b3_04_viewer_cannot_create_and_the_denial_is_audited(tmp_path: Path, app_engine: Engine) -> None:
    project = _project(app_engine, "viewer")
    with _client(tmp_path, app_engine, project["login"]) as client:
        response = client.post(f"/api/v1/projects/{project['slug']}/requests", json=GOOD_BODY, headers=_headers())
        assert response.status_code == 403
    with app_engine.connect() as conn:
        denied = conn.execute(
            text("SELECT count(*) FROM audit_events WHERE project_id = :p AND outcome = 'denied'"),
            {"p": project["project_id"]},
        ).scalar_one()
    assert denied >= 1


def test_t_b3_05_non_member_gets_404_for_list_and_create(tmp_path: Path, app_engine: Engine) -> None:
    owner = _project(app_engine, "requester")
    outsider = _project(app_engine, None)
    with _client(tmp_path, app_engine, outsider["login"]) as client:
        url = f"/api/v1/projects/{owner['slug']}/requests"
        assert client.get(url).status_code == 404
        assert client.post(url, json=GOOD_BODY, headers=_headers()).status_code == 404


def test_t_b3_06_refused_input_is_not_stored(tmp_path: Path, app_engine: Engine) -> None:
    project = _project(app_engine, "requester")
    url = f"/api/v1/projects/{project['slug']}/requests"
    cases = {
        "secret name": GOOD_BODY | {"configuration": {"db_password": "x"}},
        # A made-up key in AWS format, built at run time so no key-shaped literal sits in the source.
        "secret value": GOOD_BODY | {"configuration": {"note": "AKIA" + "X" * 16}},
        "blocked type": GOOD_BODY | {"resource_type": "aws_iam_role"},
        "unknown type": GOOD_BODY | {"resource_type": "aws_made_up"},
        "oversize": GOOD_BODY | {"configuration": {"blob": "a" * 20000}},
    }
    with _client(tmp_path, app_engine, project["login"]) as client:
        for label, body in cases.items():
            response = client.post(url, json=body, headers=_headers(label.replace(" ", "")))
            assert response.status_code == 400, label
        # M4: an unknown target is 404, the same answer as a hidden one.
        unknown = client.post(url, json=GOOD_BODY | {"target_key": "no-such-target"}, headers=_headers("unknown"))
        assert unknown.status_code == 404
        assert unknown.json() == {"detail": "not found"}
    with app_engine.connect() as conn:
        stored = conn.execute(
            text("SELECT count(*) FROM requests WHERE project_id = :p"), {"p": project["project_id"]}
        ).scalar_one()
    assert stored == 0


def test_m3_an_account_id_is_refused_in_every_request_field(tmp_path: Path, app_engine: Engine) -> None:
    """M3: the placeholder account ID is refused in the target key, the resource type, the summary, and a configuration
    value, key or nested value. Each refusal is a 400 and nothing is stored."""
    account = "123456789012"  # the documented placeholder, not a real account
    project = _project(app_engine, "requester")
    url = f"/api/v1/projects/{project['slug']}/requests"
    cases = {
        "target key": GOOD_BODY | {"target_key": account},
        "summary": GOOD_BODY | {"summary": f"Subnet for account {account}"},
        "configuration value": GOOD_BODY | {"configuration": {"vpc": account}},
        "configuration key": GOOD_BODY | {"configuration": {account: "vpc-ref"}},
        "configuration nested": GOOD_BODY | {"configuration": {"options": {"tags": ["web", {"vpc": account}]}}},
    }
    with _client(tmp_path, app_engine, project["login"]) as client:
        for label, body in cases.items():
            response = client.post(url, json=body, headers=_headers(label.replace(" ", "")))
            assert response.status_code == 400, label
            assert account not in response.text, label  # the refusal never echoes the value
    with app_engine.connect() as conn:
        stored = conn.execute(
            text("SELECT count(*) FROM requests WHERE project_id = :p"), {"p": project["project_id"]}
        ).scalar_one()
    assert stored == 0


def test_t_b3_07_agents_and_connections_are_project_scoped(tmp_path: Path, app_engine: Engine) -> None:
    alpha = _project(app_engine, "viewer")
    beta = _project(app_engine, "viewer")
    with app_engine.begin() as conn:
        agent_id = conn.execute(
            insert(agents)
            .values(project_id=alpha["project_id"], name=f"agent-{uid()}", principal_ref="mcp")
            .returning(agents.c.id)
        ).scalar_one()
        conn.execute(
            insert(agent_sessions).values(
                project_id=alpha["project_id"], agent_id=agent_id, execution_mode="manual_ide"
            )
        )
        conn.execute(
            insert(aws_accounts).values(
                project_id=alpha["project_id"],
                label=f"uat-{uid()}",
                environment="uat",
                account_ref="account-ref-alpha",
            )
        )
        conn.execute(
            insert(repository_connections).values(
                project_id=alpha["project_id"], label=f"src-{uid()}", repo_ref="owner/source-alpha"
            )
        )
    with _client(tmp_path, app_engine, alpha["login"]) as client:
        agents_view = client.get(f"/api/v1/projects/{alpha['slug']}/agents").json()
        connections = client.get(f"/api/v1/projects/{alpha['slug']}/connections").json()
        assert len(agents_view) == 1 and agents_view[0]["execution_mode"] == "manual_ide"
        assert len(connections["aws_accounts"]) == 1
        assert "account-ref" not in str(connections)  # references only, never account identifiers
        assert len(connections["repositories"]) == 1
    with _client(tmp_path, app_engine, beta["login"]) as client:
        assert client.get(f"/api/v1/projects/{alpha['slug']}/connections").status_code == 404
        beta_connections = client.get(f"/api/v1/projects/{beta['slug']}/connections").json()
        assert beta_connections == {"aws_accounts": [], "repositories": []}


def test_t_b3_08_future_integrations_fail_clearly_until_configured() -> None:
    with pytest.raises(NotConfiguredError, match="Stage D"):
        NotConfiguredAwsInventory().list_resources("proj-demo", "uat")
    with pytest.raises(NotConfiguredError, match="Stage G"):
        NotConfiguredPlanReviewer().review("req-1", "0" * 64)
    with pytest.raises(NotConfiguredError, match="Stage G"):
        NotConfiguredApprovalGate().is_approved("req-1", "0" * 64)
    with pytest.raises(NotConfiguredError, match="owner-approved"):
        NotConfiguredWorkflowDispatcher().dispatch("req-1", "plan")
