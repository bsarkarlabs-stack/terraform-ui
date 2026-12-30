"""Stage F through the real app with the REAL offline validator: MCP submit, main.py wiring, validator/worker.sh,
local commit, report API. The Cursor agent is SIMULATED. Needs the worker of test_validation_real_validator.py;
without SBE_REAL_VALIDATOR_WORK the test is skipped, and a skip is not a pass.
"""

from __future__ import annotations

import os
import time
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, insert, select

from app.config import AppSettings
from app.db.schema import projects, requests, stacks
from app.main import create_app
from app.services.validation import git
from app.settings import McpSettings
from tests.db.helpers import uid
from tests.db.stage_b_support import GOOD_CONFIG, make_project, make_target, make_user
from tests.db.test_app_validation_wiring import TOKEN, _call
from tests.mcp_agent_support import open_session
from tests.validation_support import STACK, make_source, note

WORK = os.environ.get("SBE_REAL_VALIDATOR_WORK")
pytestmark = pytest.mark.skipif(not WORK, reason="no real validator worker (SBE_REAL_VALIDATOR_WORK)")


def test_submit_is_validated_for_real_committed_once_and_reported(
    app_engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("APP_ENV", "local")
    monkeypatch.setenv("SBE_DISCOVERY_MINUTES", "0")
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    viewer = make_user(app_engine, project, "viewer")
    with app_engine.begin() as conn:
        conn.execute(insert(stacks).values(project_id=project["id"], target_id=target["id"], source_dir=STACK))
        slug = conn.execute(select(projects.c.slug).where(projects.c.id == project["id"])).scalar_one()
    source = make_source(tmp_path)
    source_head = git(["rev-parse", "HEAD"], cwd=source)
    work = Path(WORK or "")
    settings = McpSettings(
        token=TOKEN,
        projects=frozenset({slug}),
        work_dir=work,
        source_repo=str(source),
        lease_ttl=timedelta(minutes=15),
        seed_demo=False,
    )
    app_settings = AppSettings(
        app_env="local",
        database_url=None,
        auth_mode="local_test",
        dev_user_login=viewer["login"],
        heartbeat_timeout=timedelta(seconds=120),
        sweep_interval=timedelta(seconds=15),
    )
    credential = open_session(app_engine, slug, "cursor-owner")

    app = create_app(settings, app_settings=app_settings, engine=app_engine)
    with TestClient(app, base_url="http://127.0.0.1:8000") as client:
        code = _call(
            client,
            credential,
            "create_request_from_cursor",
            project_slug=slug,
            holder="cursor-owner",
            target_key=target["key"],
            operation="create",
            resource_type="aws_subnet",
            summary="Real validator",
            configuration=dict(GOOD_CONFIG),
            idempotency_key=f"f-{uid()}",
        )["code"]
        claimed = _call(client, credential, "claim_request", request_id=code, holder="cursor-owner")
        note()(work / claimed["workspace"])
        submitted = _call(client, credential, "submit_code_diff", request_id=code)
        state = ""
        deadline = time.monotonic() + 400
        while state not in ("CodeCommitted", "NeedsCorrection") and time.monotonic() < deadline:
            time.sleep(1)
            with app_engine.connect() as conn:
                state = conn.execute(select(requests.c.state).where(requests.c.code == code)).scalar_one()
        report = client.get(f"/api/v1/projects/{slug}/requests/{code}/validation").json()

    assert submitted["validation"]["status"] in ("queued", "passed", "not_run"), report
    assert {"findings", "retries_remaining", "terminal", "next_action"} <= set(submitted)
    assert state == "CodeCommitted", report
    assert [(run["status"], run["mode"]) for run in report["runs"]] == [("passed", "real")]
    assert report["commit"]["branch"] == f"req/{code}"
    assert report["feedback"]["next_action"] == "none"
    assert git(["rev-parse", "HEAD"], cwd=source) == source_head
