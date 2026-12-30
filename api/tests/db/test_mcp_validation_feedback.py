"""T-F04: MCP submit_code_diff returns the same feedback shape as the dashboard validation API.

The Cursor agent and the validator are SIMULATED. Git and PostgreSQL are real.
"""

from __future__ import annotations

import time
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, insert, select

from app.config import AppSettings
from app.db.schema import requests, stacks, validation_results
from app.domain.validation_feedback import FINDING_FIELDS
from app.main import create_app
from app.mcp_server import _stored_feedback
from app.services.validation import git
from app.settings import McpSettings
from tests.db.helpers import uid
from tests.db.stage_b_support import GOOD_CONFIG, make_project, make_target, make_user
from tests.db.test_app_validation_wiring import TOKEN, _call
from tests.mcp_agent_support import open_session
from tests.validation_support import PASS, STACK, log, make_source, note, simulated_worker

FEEDBACK_KEYS = {
    "request_id",
    "status",
    "attempt",
    "max_attempts",
    "retries_remaining",
    "terminal",
    "next_action",
    "findings",
    "omitted_count",
    "base_sha",
    "diff_sha256",
    "mode",
}


def _app(app_engine: Engine, tmp_path: Path, slug: str, source: Path, login: str) -> TestClient:
    settings = McpSettings(
        token=TOKEN,
        projects=frozenset({slug}),
        work_dir=tmp_path / "work",
        source_repo=str(source),
        lease_ttl=timedelta(minutes=15),
        seed_demo=False,
    )
    app_settings = AppSettings(
        app_env="local",
        database_url=None,
        auth_mode="local_test",
        dev_user_login=login,
        heartbeat_timeout=timedelta(seconds=120),
        sweep_interval=timedelta(seconds=15),
    )
    app = create_app(settings, app_settings=app_settings, engine=app_engine)
    return TestClient(app, base_url="http://127.0.0.1:8000")


def test_mcp_submit_and_dashboard_share_feedback_shape(
    app_engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("APP_ENV", "local")
    monkeypatch.setenv("SBE_DISCOVERY_MINUTES", "0")
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    viewer = make_user(app_engine, project, "viewer")
    with app_engine.begin() as conn:
        conn.execute(insert(stacks).values(project_id=project["id"], target_id=target["id"], source_dir=STACK))
    source = make_source(tmp_path)
    source_head = git(["rev-parse", "HEAD"], cwd=source)
    work = tmp_path / "work"
    credential = open_session(app_engine, project["slug"], "cursor-owner")
    fail = (1, log(fmt=1, tflint=0, trivy=0, init=0, validate=0), {})

    with _app(app_engine, tmp_path, project["slug"], source, viewer["login"]) as client:
        code = _call(
            client,
            credential,
            "create_request_from_cursor",
            project_slug=project["slug"],
            holder="cursor-owner",
            target_key=target["key"],
            operation="create",
            resource_type="aws_subnet",
            summary="F04 MCP shape",
            configuration=dict(GOOD_CONFIG),
            idempotency_key=f"f-{uid()}",
        )["code"]
        claimed = _call(client, credential, "claim_request", request_id=code, holder="cursor-owner")
        note()(work / claimed["workspace"])
        with simulated_worker(work, {"base": PASS, "candidate": fail}):
            submitted = _call(client, credential, "submit_code_diff", request_id=code)
            state = ""
            deadline = time.monotonic() + 60
            while state != "NeedsCorrection" and time.monotonic() < deadline:
                time.sleep(0.2)
                with app_engine.connect() as conn:
                    state = conn.execute(select(requests.c.state).where(requests.c.code == code)).scalar_one()
        report = client.get(f"/api/v1/projects/{project['slug']}/requests/{code}/validation").json()

    assert submitted["state"] == "CodeReady"
    assert "lease_token" not in submitted
    assert set(submitted["validation"]) == FEEDBACK_KEYS
    assert submitted["validation"]["status"] in ("queued", "failed")
    assert {"findings", "retries_remaining", "terminal", "next_action"} <= set(submitted)
    assert state == "NeedsCorrection"
    dashboard = report["feedback"]
    assert set(dashboard) == FEEDBACK_KEYS
    stored = _stored_feedback(app_engine, code, dashboard["diff_sha256"], dashboard["max_attempts"])
    assert stored == dashboard
    assert stored is not None
    assert stored["status"] == "failed"
    assert stored["next_action"] == "correct_and_resubmit"
    assert stored["findings"]
    for item in stored["findings"]:
        assert set(item) == set(FINDING_FIELDS)
        assert "message" not in item
    with app_engine.connect() as conn:
        row_id = conn.execute(select(requests.c.id).where(requests.c.code == code)).scalar_one()
        statuses = list(
            conn.execute(select(validation_results.c.status).where(validation_results.c.request_id == row_id)).scalars()
        )
    assert statuses == ["failed"]
    assert git(["rev-parse", "HEAD"], cwd=source) == source_head
