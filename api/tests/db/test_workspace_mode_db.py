"""Per-project workspace mode on real PostgreSQL 16 (migration 0036).

Covers the column and its check, the admin switch behind the workspace_mode flag, the claim resolver reading the mode,
and a worktree claim made from the database binding. Synthetic identifiers and a temporary local Git repository only.
"""

from __future__ import annotations

import json
import os
import subprocess
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, insert, select, update
from sqlalchemy.exc import IntegrityError

from app.config import AppSettings
from app.db.schema import audit_events, projects, repository_connections, requests
from app.discovery.source_registry import REGISTRY_FILE_ENV
from app.domain.branch_naming import feature_branch_name
from app.main import create_app
from app.services.workspace import Workspaces
from app.services.workspace_binding import database_resolver
from app.settings import McpSettings
from tests.db.helpers import new_request
from tests.db.stage_b_support import make_project, make_source_repo, make_target, make_user
from tests.db.test_mcp_session_credential import TOKEN


@pytest.fixture(autouse=True)
def _local_app_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "local")


def _client(engine: Engine, tmp_path: Path, slug: str, login: str, features: frozenset[str]) -> TestClient:
    mcp_settings = McpSettings(
        token=TOKEN,
        projects=frozenset({slug}),
        work_dir=tmp_path / "work",
        source_repo=str(tmp_path / "source"),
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
        features=features,
    )
    app = create_app(mcp_settings, app_settings=settings, engine=engine)
    return TestClient(app, base_url="http://127.0.0.1:8000")


def test_new_projects_default_to_isolated_and_the_check_refuses_other_values(app_engine: Engine) -> None:
    project = make_project(app_engine)
    with app_engine.connect() as conn:
        mode = conn.execute(select(projects.c.workspace_mode).where(projects.c.id == project["id"])).scalar_one()
    assert mode == "isolated"
    with pytest.raises(IntegrityError), app_engine.begin() as conn:
        conn.execute(update(projects).where(projects.c.id == project["id"]).values(workspace_mode="direct"))


def test_the_switch_is_off_by_default_and_needs_manage_project_when_on(
    app_engine: Engine, tmp_path: Path
) -> None:
    project = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    viewer = make_user(app_engine, project, "viewer")
    api = f"/api/v1/projects/{project['slug']}/workspace-mode"

    with _client(app_engine, tmp_path, project["slug"], admin["login"], frozenset()) as off:
        assert off.get(api).status_code == 404  # flag off answers 404

    with _client(app_engine, tmp_path, project["slug"], admin["login"], frozenset({"workspace_mode"})) as client:
        assert client.get(api).json() == {"mode": "isolated"}
        assert client.put(api, json={"mode": "direct"}).status_code == 400
        assert client.put(api, json={"mode": "worktree"}).json() == {"mode": "worktree"}
        assert client.get(api).json() == {"mode": "worktree"}

    with _client(app_engine, tmp_path, project["slug"], viewer["login"], frozenset({"workspace_mode"})) as other:
        assert other.put(api, json={"mode": "isolated"}).status_code == 403

    with app_engine.connect() as conn:
        actions = conn.execute(select(audit_events.c.action)).scalars().all()
    assert "project.workspace_mode" in actions


def test_a_worktree_claim_uses_the_project_mode_and_leaves_the_source_checkout_alone(
    app_engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = make_source_repo(tmp_path)
    registry = tmp_path / "sources.json"
    registry.write_text(json.dumps({"sources": {"demo-repo": {"path": str(source)}}}), encoding="utf-8")
    monkeypatch.setenv(REGISTRY_FILE_ENV, str(registry))

    project = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    target = make_target(app_engine, project)
    with app_engine.begin() as conn:
        conn.execute(
            insert(repository_connections).values(
                project_id=project["id"],
                label="demo",
                provider="github",
                repo_ref="example-org/demo-repo",
                default_branch="main",
                status="unverified",
                source_name="demo-repo",
            )
        )
        conn.execute(update(projects).where(projects.c.id == project["id"]).values(workspace_mode="worktree"))
        request_id = new_request(conn, project["id"], target["id"], user_id=admin["id"])
        code = conn.execute(select(requests.c.code).where(requests.c.id == request_id)).scalar_one()

    environ = {REGISTRY_FILE_ENV: str(registry), "APP_ENV": "local"}
    binding = database_resolver(app_engine, environ)(code)
    assert binding.mode == "worktree"
    assert binding.source == source

    head = _git(source, "rev-parse", "HEAD")
    # The branch name follows the naming rule for an 8-hex request id; the claim itself uses the stored code.
    name = feature_branch_name("req-0a1b2c3d", date(2027, 1, 1), "Add subnet")
    workspaces = Workspaces(tmp_path / "claims", None, resolver=database_resolver(app_engine, environ),
                            state_root=tmp_path / "state")
    folder = workspaces.create(code, feature_branch=name)

    assert _git(tmp_path / "claims" / folder, "rev-parse", "--abbrev-ref", "HEAD") == name
    assert _git(source, "rev-parse", "--abbrev-ref", "HEAD") == "main"
    assert _git(source, "rev-parse", "HEAD") == head
    assert _git(source, "status", "--porcelain") == ""


def _git(cwd: Path, *args: str) -> str:
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid"}
    env.update({"GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"})
    # Test-only helper: fixed git arguments in a temporary repository.
    result = subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True, env=env)  # noqa: S603,S607
    return result.stdout.strip()

