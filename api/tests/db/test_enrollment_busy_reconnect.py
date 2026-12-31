"""Reconnect is refused while the agent still holds a request (agent_busy), on real PostgreSQL 16.

Steps 2 of the Cursor onboarding plan. The agent registers, claims a dashboard request, and then a second enrollment
for the same agent name is refused. The old session keeps its lease and stays open, and no second session is created.

Simulated client only: no real Cursor. Synthetic identifiers. No network, no AWS, no Terraform.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import Engine, insert

from app.db.schema import stacks
from app.services.agent_enrollment import BUSY_MESSAGE
from tests.db.stage_b_support import GOOD_CONFIG, make_project, make_target, make_user, uid
from tests.db.test_e02_cursor_context_view import _client, _enable_mcp
from tests.db.test_enrollment_credentials_rotation import _open_sessions
from tests.db.test_mcp_session_credential import _call, _ok


@pytest.fixture(autouse=True)
def _local_app_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "local")


def test_reconnect_while_holding_a_request_is_refused_and_the_old_session_stays(
    app_engine: Engine, tmp_path: Path
) -> None:
    project = make_project(app_engine)
    _enable_mcp(app_engine, project)
    admin = make_user(app_engine, project, "admin")
    target = make_target(app_engine, project)
    with app_engine.begin() as conn:
        conn.execute(insert(stacks).values(project_id=project["id"], target_id=target["id"], source_dir="stack"))
    api = f"/api/v1/projects/{project['slug']}"

    with _client(app_engine, tmp_path, project["slug"], admin["login"]) as client:
        first = client.post(f"{api}/agent-enrollments")
        assert first.status_code == 201, first.text
        first_credential = first.json()["session_credential"]
        is_error, _ = _call(
            client,
            first_credential,
            "register_agent",
            project_slug=project["slug"],
            agent_name="sim-cursor",
            enrollment_code=first.json()["code"],
        )
        assert not is_error
        assert _open_sessions(app_engine, project["id"], "sim-cursor") == 1

        created = client.post(
            f"{api}/requests",
            json={
                "target_key": target["key"],
                "operation": "create",
                "resource_type": "aws_subnet",
                "summary": "busy reconnect",
                "configuration": dict(GOOD_CONFIG),
            },
            headers={"Idempotency-Key": f"busy-{uid()}"},
        )
        assert created.status_code == 201, created.text
        code = created.json()["code"]
        _ok(client, first_credential, "claim_request", request_id=code, holder="sim-cursor")

        # The claim opens its own agent session for the holder, so the agent has two open sessions here.
        open_before = _open_sessions(app_engine, project["id"], "sim-cursor")

        # A second enrollment for the same agent name while the first session holds the request.
        second = client.post(f"{api}/agent-enrollments")
        assert second.status_code == 201, second.text
        second_is_error, second_text = _call(
            client,
            second.json()["session_credential"],
            "register_agent",
            project_slug=project["slug"],
            agent_name="sim-cursor",
            enrollment_code=second.json()["code"],
        )
        assert second_is_error
        assert BUSY_MESSAGE in second_text

        # The refusal rolls back: no new session is created and the held session stays open.
        assert _open_sessions(app_engine, project["id"], "sim-cursor") == open_before
        still = _call(client, first_credential, "heartbeat", request_id=code)
        assert not still[0], still[1]
