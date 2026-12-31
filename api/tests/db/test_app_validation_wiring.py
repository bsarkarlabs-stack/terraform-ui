"""Stage E and F through the real app (create_app, HTTP MCP, PostgreSQL 16): submit, validation job, local commit.

The Cursor agent and the validator result are SIMULATED. Git and PostgreSQL are real; the source is a disposable
local repository made from the existing benign fixtures.
"""

from __future__ import annotations

import time
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, insert, select

from app.db.schema import local_commits, requests, stacks, validation_results
from app.main import create_app
from app.services.agent_session_auth import SESSION_HEADER
from app.services.validation import git
from app.settings import McpSettings
from tests.db.helpers import uid
from tests.db.stage_b_support import GOOD_CONFIG, make_project, make_target
from tests.mcp_agent_support import open_session
from tests.validation_support import PASS, STACK, make_source, note, simulated_worker

TOKEN = "test-token-not-a-secret-0123456789"  # noqa: S105 - test fixture, not a real token


def _call(client: TestClient, credential: str, name: str, **arguments: Any) -> dict[str, Any]:
    response = client.post(
        "/mcp/",
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}},
        headers={
            "Accept": "application/json, text/event-stream",
            "Authorization": f"Bearer {TOKEN}",
            SESSION_HEADER: credential,
        },
    )
    assert response.status_code == 200, response.text
    result = response.json()["result"]
    assert not result.get("isError"), result["content"][0]["text"]
    content: dict[str, Any] = result["structuredContent"]
    return content


def test_simulated_submit_reaches_code_committed(
    app_engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("APP_ENV", "local")
    monkeypatch.setenv("SBE_DISCOVERY_MINUTES", "0")
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    with app_engine.begin() as conn:
        conn.execute(insert(stacks).values(project_id=project["id"], target_id=target["id"], source_dir=STACK))
    source = make_source(tmp_path)
    source_head = git(["rev-parse", "HEAD"], cwd=source)
    work = tmp_path / "work"
    settings = McpSettings(
        token=TOKEN,
        projects=frozenset({project["slug"]}),
        work_dir=work,
        source_repo=str(source),
        lease_ttl=timedelta(minutes=15),
        seed_demo=False,
    )
    credential = open_session(app_engine, project["slug"], "cursor-owner")

    with TestClient(create_app(settings, engine=app_engine), base_url="http://127.0.0.1:8000") as client:
        code = _call(
            client,
            credential,
            "create_request_from_cursor",
            project_slug=project["slug"],
            holder="cursor-owner",
            target_key=target["key"],
            operation="create",
            resource_type="aws_subnet",
            summary="Wiring test",
            configuration=dict(GOOD_CONFIG),
            idempotency_key=f"f-{uid()}",
        )["code"]
        claimed = _call(client, credential, "claim_request", request_id=code, holder="cursor-owner")
        note()(work / claimed["workspace"])
        with simulated_worker(work, {"base": PASS, "candidate": PASS}) as jobs:
            submitted = _call(client, credential, "submit_code_diff", request_id=code)
            state = ""
            deadline = time.monotonic() + 60
            while state != "CodeCommitted" and time.monotonic() < deadline:
                time.sleep(0.2)
                with app_engine.connect() as conn:
                    state = conn.execute(select(requests.c.state).where(requests.c.code == code)).scalar_one()

    assert submitted["state"] == "CodeReady"
    assert submitted["validation"]["status"] in ("queued", "passed")
    assert {"findings", "retries_remaining", "terminal", "next_action"} <= set(submitted)
    assert state == "CodeCommitted"
    assert len(jobs) == 1
    with app_engine.connect() as conn:
        row_id = conn.execute(select(requests.c.id).where(requests.c.code == code)).scalar_one()
        results = conn.execute(
            select(validation_results.c.status).where(validation_results.c.request_id == row_id)
        ).scalars()
        assert list(results) == ["passed"]
        branch = conn.execute(select(local_commits.c.branch).where(local_commits.c.request_id == row_id)).scalar_one()
    # The claim decides the feature branch (feature/YYYY-MM-DD-<code>-<task>); the commit lands on it, not on req/.
    assert branch.startswith("feature/") and f"-{code}-" in branch
    assert git(["rev-parse", "HEAD"], cwd=source) == source_head
    assert git(["for-each-ref", "--format=%(refname)"], cwd=source).decode().split() == ["refs/heads/main"]
