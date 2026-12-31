"""E02 end to end on real PostgreSQL 16: the dashboard reads the Cursor-side view of a request, and the MCP tools
and the dashboard agree on the same request. The router comes from create_app, enabled by the
cursor_context_panel flag set in this test.

Simulated client only: no real Cursor. Synthetic identifiers. Nothing is committed on submit.
"""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, insert, update

from app.config import AppSettings
from app.db.schema import projects, stacks
from app.main import create_app
from app.settings import McpSettings
from tests.db.helpers import uid
from tests.db.stage_b_support import (
    GOOD_CONFIG,
    make_project,
    make_source_repo,
    make_target,
    make_user,
)
from tests.db.test_mcp_session_credential import TOKEN, _call, _ok


@pytest.fixture(autouse=True)
def _local_app_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "local")


def _client(engine: Engine, tmp_path: Path, slug: str, login: str) -> TestClient:
    source = tmp_path / "source" if (tmp_path / "source").exists() else make_source_repo(tmp_path)
    mcp_settings = McpSettings(
        token=TOKEN,
        projects=frozenset({slug}),
        work_dir=tmp_path / "work",
        source_repo=str(source),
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
        # create_app mounts the cursor-context router behind this flag; off answers 404.
        features=frozenset({"cursor_context_panel"}),
    )
    app = create_app(mcp_settings, app_settings=settings, engine=engine)
    return TestClient(app, base_url="http://127.0.0.1:8000")



def _enable_mcp(engine: Engine, project: dict[str, Any]) -> None:
    """Turn on the project's MCP switch, as a project admin would (migration 0031, default off)."""
    with engine.begin() as conn:
        conn.execute(update(projects).where(projects.c.id == project["id"]).values(mcp_enabled=True))

def test_e02_dashboard_shows_the_cursor_side_of_a_request_and_matches_mcp(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    _enable_mcp(app_engine, project)  # the MCP switch is off by default; these tests need it on
    admin = make_user(app_engine, project, "admin")
    outsider = make_user(app_engine, None, None)  # not a member of the project
    target = make_target(app_engine, project)
    with app_engine.begin() as conn:  # no repository connection: the local source is the stack source
        conn.execute(insert(stacks).values(project_id=project["id"], target_id=target["id"], source_dir="stack"))
    api = f"/api/v1/projects/{project['slug']}"
    with _client(app_engine, tmp_path, project["slug"], admin["login"]) as client:
        enrollment = client.post(f"{api}/agent-enrollments")
        assert enrollment.status_code == 201, enrollment.text
        credential = enrollment.json()["session_credential"]
        is_error, text = _call(
            client,
            credential,
            "register_agent",
            project_slug=project["slug"],
            agent_name="sim-cursor",
            enrollment_code=enrollment.json()["code"],
        )
        assert not is_error and credential not in text

        # Dashboard -> Cursor: the dashboard creates, the simulated Cursor claims and reports.
        created = client.post(
            f"{api}/requests",
            json={
                "target_key": target["key"],
                "operation": "create",
                "resource_type": "aws_subnet",
                "summary": "E02 view",
                "configuration": dict(GOOD_CONFIG),
            },
            headers={"Idempotency-Key": f"e02v-{uid()}"},
        )
        assert created.status_code == 201, created.text
        code = created.json()["code"]
        _ok(client, credential, "claim_request", request_id=code, holder="sim-cursor")
        _ok(client, credential, "report_progress", request_id=code, message="Editing stack/main.tf", percent=30)

        view = client.get(f"{api}/requests/{code}/cursor-context")
        assert view.status_code == 200, view.text
        body = view.json()
        assert body["origin"] == "dashboard" and body["created_by_agent"] is None
        assert body["lease_holder"] == "sim-cursor"
        assert body["stack_directory"] == "stack"
        assert body["progress"][0]["message"] == "Editing stack/main.tf"
        assert body["progress"][0]["agent"] == "sim-cursor"
        # Same request as the dashboard detail and as the MCP tool: state, target and holder agree.
        detail = client.get(f"{api}/requests/{code}").json()
        # The claimed workspace folder is named after the request code, and shown only while a claim holds it.
        assert detail["workspace"] == code
        # The claim's branches and mode come from its binding: the base is the selected branch (main), the feature
        # branch is created from it, and the base commit is recorded. No source path appears in the response.
        assert detail["base_branch"] == "main"
        assert detail["feature_branch"] and detail["feature_branch"].startswith("feature/")
        assert detail["base_sha"] and len(detail["base_sha"]) == 40
        assert detail["workspace_mode"] == "isolated"
        assert str(tmp_path) not in str(detail)
        assert (detail["state"], detail["target_key"], detail["lease_holder"]) == (
            body["state"],
            body["target_key"],
            body["lease_holder"],
        )
        mcp_view = _ok(client, credential, "get_request_configuration", request_id=code)
        assert mcp_view["configuration"] == detail["configuration"]
        stack = _ok(client, credential, "get_request_stack_directory", request_id=code)
        assert stack["stack_directory"] == body["stack_directory"]

        # Cursor -> dashboard: a Cursor-origin request shows its creating agent on the same view.
        # The first request holds its stack, so the Cursor-origin request uses a second target and stack.
        other_target = make_target(app_engine, project)
        with app_engine.begin() as conn:
            conn.execute(
                insert(stacks).values(project_id=project["id"], target_id=other_target["id"], source_dir="stack")
            )
        from_cursor = _ok(
            client,
            credential,
            "create_request_from_cursor",
            project_slug=project["slug"],
            holder="sim-cursor",
            target_key=other_target["key"],
            operation="create",
            resource_type="aws_subnet",
            summary="E02 from Cursor",
            configuration={**GOOD_CONFIG, "cidr_block": "10.10.9.0/24"},
            idempotency_key=f"e02c-{uid()}",
        )
        cursor_view = client.get(f"{api}/requests/{from_cursor['code']}/cursor-context").json()
        assert cursor_view["origin"] == "cursor" and cursor_view["created_by_agent"] == "sim-cursor"
        assert cursor_view["lease_holder"] is None and cursor_view["progress"] == []
        assert client.get(f"{api}/requests/{from_cursor['code']}").json()["workspace"] is None

        # The view never carries the credential, a lease token or a configuration value.
        assert credential not in json.dumps([body, cursor_view])
        assert "lease_token" not in json.dumps([body, cursor_view])

    # A user outside the project gets the same answer as for an unknown request (404), with no view.
    with _client(app_engine, tmp_path, project["slug"], outsider["login"]) as other:
        hidden = other.get(f"{api}/requests/{code}/cursor-context")
    assert hidden.status_code == 404
