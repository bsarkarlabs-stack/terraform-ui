"""E23-1 and T-E02 on real PostgreSQL 16, through the real app: the session credential in the HTTP header, checked on
every claim-bound call, and both request origins between the dashboard API and the simulated Cursor client."""

from __future__ import annotations

import json
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from mcp.server.fastmcp.exceptions import ToolError
from sqlalchemy import Engine, insert, select, update

from app.config import AppSettings
from app.db.schema import agent_sessions, audit_events, platform_events, projects, requests, stacks
from app.domain.agent_source import SIMULATED_SOURCE, SOURCE_HEADER
from app.domain.leases import digest
from app.main import create_app
from app.mcp_server import NO_HELD_LEASE, SESSION_NOT_VALID, SESSION_REQUIRED, build_mcp
from app.services.activity import ActivityLog
from app.services.agent_session_auth import SESSION_HEADER, new_credential
from app.services.request_queue import NOT_IN_SCOPE
from app.services.validation import ValidationInput
from app.settings import McpSettings
from tests.db.helpers import uid
from tests.db.stage_b_support import (
    GOOD_CONFIG,
    Clock,
    call_tool,
    git,
    make_project,
    make_source_repo,
    make_target,
    make_user,
    queue_for,
)
from tests.db.test_stage_e_context import REPOSITORY, _stack
from tests.mcp_agent_support import open_session, with_agents

TOKEN = "test-token-not-a-secret-0123456789"  # noqa: S105 - test fixture, not a real token


@pytest.fixture(autouse=True)
def _local_app_env(monkeypatch: pytest.MonkeyPatch) -> None:
    # The network rules read APP_ENV. These tests run as the local stack does.
    monkeypatch.setenv("APP_ENV", "local")


def _client(engine: Engine, tmp_path: Path, slugs: list[str], login: str = "session-owner") -> TestClient:
    tmp_path.mkdir(exist_ok=True)
    source = tmp_path / "source"
    mcp_settings = McpSettings(
        token=TOKEN,
        projects=frozenset(slugs),
        work_dir=tmp_path / "work",
        source_repo=str(source if source.exists() else make_source_repo(tmp_path)),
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
    return TestClient(create_app(mcp_settings, app_settings=settings, engine=engine), base_url="http://127.0.0.1:8000")


def _rpc(client: TestClient, credential: str | None, name: str, **arguments: Any) -> dict[str, Any]:
    headers = {
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
        "Authorization": f"Bearer {TOKEN}",
        SOURCE_HEADER: SIMULATED_SOURCE,
    }
    if credential is not None:
        headers[SESSION_HEADER] = credential
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}}
    response = client.post("/mcp/", json=body, headers=headers)
    assert response.status_code == 200, response.text
    result: dict[str, Any] = response.json()["result"]
    return result


def _call(client: TestClient, credential: str | None, name: str, **arguments: Any) -> tuple[bool, str]:
    result = _rpc(client, credential, name, **arguments)
    return bool(result.get("isError")), json.dumps(result)


def _ok(client: TestClient, credential: str, name: str, **arguments: Any) -> Any:
    result = _rpc(client, credential, name, **arguments)
    assert not result.get("isError"), result
    structured = result.get("structuredContent")
    if structured is None:
        return json.loads(result["content"][0]["text"])
    return structured["result"] if set(structured) == {"result"} else structured


def _create_args(slug: str, target_key: str, holder: str) -> dict[str, Any]:
    return {
        "project_slug": slug,
        "holder": holder,
        "target_key": target_key,
        "operation": "create",
        "resource_type": "aws_subnet",
        "summary": "Session credential test",
        "configuration": dict(GOOD_CONFIG),
        "idempotency_key": f"e23-{uid()}",
    }


MUTATIONS = ("claim_request", "heartbeat", "report_progress", "update_request_status", "submit_code_diff")
READS = (
    "server_status",
    "list_pending_requests",
    "get_request_configuration",
    "get_project_context",
    "get_aws_inventory",
    "get_deployment_result",
    "get_terraform_schema",
    "get_project_stack_context",
    "get_request_stack_directory",
)


def _arguments(name: str, code: str, slug: str, target_key: str) -> dict[str, Any]:
    by_name: dict[str, dict[str, Any]] = {
        "server_status": {},
        "list_pending_requests": {},
        "claim_request": {"request_id": code, "holder": "agent-a"},
        "get_request_configuration": {"request_id": code},
        "heartbeat": {"request_id": code},
        "report_progress": {"request_id": code, "message": "Editing"},
        "get_project_context": {"project_slug": slug},
        "get_aws_inventory": {"project_slug": slug, "target_key": target_key},
        "get_deployment_result": {"request_id": code},
        "get_terraform_schema": {"resource_type": "aws_subnet"},
        "update_request_status": {"request_id": code, "target_state": "Failed"},
        "submit_code_diff": {"request_id": code},
        "get_project_stack_context": {"project_slug": slug},
        "get_request_stack_directory": {"request_id": code},
    }
    return by_name[name]


def _state(engine: Engine, code: str) -> str:
    with engine.connect() as conn:
        return str(conn.execute(select(requests.c.state).where(requests.c.code == code)).scalar_one())



def _enable_mcp(engine: Engine, project: dict[str, Any]) -> None:
    """Turn on the project's MCP switch, as a project admin would (migration 0031, default off)."""
    with engine.begin() as conn:
        conn.execute(update(projects).where(projects.c.id == project["id"]).values(mcp_enabled=True))

def test_every_mutation_is_refused_without_a_valid_session(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    other = make_project(app_engine)
    target = make_target(app_engine, project)
    owner = open_session(app_engine, project["slug"], "agent-a")
    foreign = open_session(app_engine, other["slug"], "agent-a")
    revoked = open_session(app_engine, project["slug"], "agent-r")
    expired = open_session(app_engine, project["slug"], "agent-e")
    now = datetime.now(UTC)
    with app_engine.begin() as conn:
        conn.execute(
            update(agent_sessions)
            .where(agent_sessions.c.credential_digest == digest(revoked))
            .values(status="closed", ended_at=now, revoked_at=now, revoked_reason="test")
        )
        conn.execute(
            update(agent_sessions)
            .where(agent_sessions.c.credential_digest == digest(expired))
            .values(expires_at=now - timedelta(minutes=1))
        )
    cases = [
        (None, SESSION_REQUIRED),
        ("not-a-credential", SESSION_REQUIRED),
        (new_credential(), SESSION_NOT_VALID),
        (revoked, "revoked"),
        (expired, "expired"),
        (foreign, NOT_IN_SCOPE),
    ]
    with _client(app_engine, tmp_path, [project["slug"], other["slug"]]) as client:
        args = _create_args(project["slug"], target["key"], "agent-a")
        code = _ok(client, owner, "create_request_from_cursor", **args)["code"]
        scoped = (
            *MUTATIONS,
            "get_request_configuration",
            "get_project_context",
            "get_aws_inventory",
            "get_deployment_result",
            "get_project_stack_context",
            "get_request_stack_directory",
        )
        for credential, message in cases:
            names = (*MUTATIONS, *READS) if credential is not foreign else scoped
            for name in names:
                is_error, text = _call(
                    client, credential, name, **_arguments(name, code, project["slug"], target["key"])
                )
                assert is_error and message in text, (name, message, text)
            args = _create_args(project["slug"], target["key"], "agent-a")
            is_error, text = _call(client, credential, "create_request_from_cursor", **args)
            assert is_error and message in text, (message, text)
        pending = _ok(client, foreign, "list_pending_requests")
        assert code not in [item["request_id"] for item in pending]
    assert _state(app_engine, code) == "Pending"


def test_a_claim_belongs_to_its_session_and_holder_name(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    owner = open_session(app_engine, project["slug"], "agent-a")
    second = open_session(app_engine, project["slug"], "agent-b")
    with _client(app_engine, tmp_path, [project["slug"]]) as client:
        args = _create_args(project["slug"], target["key"], "agent-a")
        code = _ok(client, owner, "create_request_from_cursor", **args)["code"]
        is_error, text = _call(client, second, "claim_request", request_id=code, holder="agent-a")
        assert is_error and "agent name of this session" in text
        is_error, claimed = _call(client, owner, "claim_request", request_id=code, holder="agent-a")
        assert not is_error and "lease_token" not in claimed and owner not in claimed
        for name in (*MUTATIONS[1:], "get_request_configuration", "get_request_stack_directory"):
            is_error, text = _call(client, second, name, **_arguments(name, code, project["slug"], target["key"]))
            assert is_error and NO_HELD_LEASE in text, (name, text)
        _ok(client, owner, "heartbeat", request_id=code)
    assert _state(app_engine, code) == "Claimed"
    # A new server process has no lease token: the claim cannot be used until it expires and is claimed again.
    with _client(app_engine, tmp_path, [project["slug"]]) as client:
        is_error, text = _call(client, owner, "heartbeat", request_id=code)
        assert is_error and NO_HELD_LEASE in text


def test_a_session_is_checked_again_on_the_next_call(app_engine: Engine, tmp_path: Path) -> None:
    """Per-call verification: a session revoked after a successful read cannot make the next call."""
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    owner = open_session(app_engine, project["slug"], "agent-a")
    with _client(app_engine, tmp_path, [project["slug"]]) as client:
        args = _create_args(project["slug"], target["key"], "agent-a")
        code = _ok(client, owner, "create_request_from_cursor", **args)["code"]
        _ok(client, owner, "list_pending_requests")
        now = datetime.now(UTC)
        with app_engine.begin() as conn:
            conn.execute(
                update(agent_sessions)
                .where(agent_sessions.c.credential_digest == digest(owner))
                .values(status="closed", ended_at=now, revoked_at=now, revoked_reason="test")
            )
        is_error, text = _call(client, owner, "claim_request", request_id=code, holder="agent-a")
        assert is_error and "revoked" in text
        is_error, text = _call(client, owner, "list_pending_requests")
        assert is_error and "revoked" in text
    assert _state(app_engine, code) == "Pending"


def test_t_e02_dashboard_to_cursor_and_cursor_to_dashboard(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    _enable_mcp(app_engine, project)  # the MCP switch is off by default; these tests need it on
    admin = make_user(app_engine, project, "admin")
    target = make_target(app_engine, project)
    with app_engine.begin() as conn:  # no repository connection: the local SBE_SOURCE_REPO is its source
        conn.execute(insert(stacks).values(project_id=project["id"], target_id=target["id"], source_dir="stack"))
    api = f"/api/v1/projects/{project['slug']}"
    with _client(app_engine, tmp_path, [project["slug"]], admin["login"]) as client:
        # Enrollment from the dashboard API. Registration presents the session credential that came with the code.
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
        with app_engine.connect() as conn:  # the declared source labels the agent's own session too
            source = conn.execute(
                select(agent_sessions.c.source).where(agent_sessions.c.credential_digest == digest(credential))
            ).scalar_one()
        assert source == SIMULATED_SOURCE

        # Dashboard -> Cursor.
        body = {
            "target_key": target["key"],
            "operation": "create",
            "resource_type": "aws_subnet",
            "summary": "From the dashboard",
            "configuration": dict(GOOD_CONFIG),
        }
        created = client.post(f"{api}/requests", json=body, headers={"Idempotency-Key": f"e02-{uid()}"})
        assert created.status_code == 201, created.text
        code = created.json()["code"]
        assert code in [item["request_id"] for item in _ok(client, credential, "list_pending_requests")]
        before = datetime.now(UTC)
        claimed = _ok(client, credential, "claim_request", request_id=code, holder="sim-cursor")
        ttl = datetime.fromisoformat(claimed["lease_expires_at"]) - before
        assert timedelta(minutes=14) < ttl <= timedelta(minutes=16)
        assert claimed["base_revision"] == git(tmp_path / "source", "rev-parse", "HEAD").strip()
        assert "lease_token" not in claimed
        configuration = _ok(client, credential, "get_request_configuration", request_id=code)
        assert configuration["configuration"] == GOOD_CONFIG
        schema = _ok(client, credential, "get_terraform_schema", resource_type="aws_subnet")
        assert schema["fields"]
        context = _ok(client, credential, "get_project_stack_context", project_slug=project["slug"])
        assert [item["key"] for item in context["targets"]] == [target["key"]]
        assert [stack["source_dir"] for stack in context["targets"][0]["stacks"]] == ["stack"]
        directory = _ok(client, credential, "get_request_stack_directory", request_id=code)
        assert directory["stack_directory"] == "stack"

        _ok(client, credential, "report_progress", request_id=code, message="x" * 200, percent=50)
        is_error, text = _call(client, credential, "report_progress", request_id=code, message="x" * 201)
        assert is_error and "1 to 200" in text

        main_tf = tmp_path / "work" / code / "stack" / "main.tf"  # append a comment to the existing fixture
        main_tf.write_bytes(main_tf.read_bytes() + b"# simulated agent edit\n")
        submitted = _ok(client, credential, "submit_code_diff", request_id=code)
        assert submitted["state"] == "CodeReady"
        assert submitted["changed_files"] == ["stack/main.tf"]
        assert submitted["validation"]["status"] == "queued"  # handed to the Stage F pipeline; not a pass
        assert {"findings", "retries_remaining", "terminal", "next_action"} <= set(submitted)
        shown = client.get(f"{api}/requests/{code}").json()
        assert shown["state"] == "CodeReady" and shown["origin"] == "dashboard"
        assert credential not in json.dumps(shown) and "lease_token" not in json.dumps(shown)

        # Cursor -> dashboard. CodeReady is still open, so F.4 refuses a second create on that stack.
        # The Cursor origin uses its own target and stack; dashboard-to-Cursor already proved the first stack.
        cursor_target = make_target(app_engine, project)
        with app_engine.begin() as conn:
            conn.execute(
                insert(stacks).values(project_id=project["id"], target_id=cursor_target["id"], source_dir="stack")
            )
        args = _create_args(project["slug"], cursor_target["key"], "sim-cursor")
        args["configuration"] = {**GOOD_CONFIG, "cidr_block": "10.10.9.0/24"}
        from_cursor = _ok(client, credential, "create_request_from_cursor", **args)
        shown = client.get(f"{api}/requests/{from_cursor['code']}").json()
        assert shown["origin"] == "cursor" and shown["state"] == "Pending"
        assert shown["target_key"] == cursor_target["key"]

        # Current limit (E03, H5): once the project has a repository connection, its claims are refused, because no
        # source path is stored for a connection. The verified reference is still shown to the agent.
        _stack(app_engine, project, target, "network")
        context = _ok(client, credential, "get_project_stack_context", project_slug=project["slug"])
        assert REPOSITORY in json.dumps(context)
        is_error, text = _call(client, credential, "claim_request", request_id=from_cursor["code"], holder="sim-cursor")
        assert is_error and "No Terraform source is configured" in text

    with app_engine.connect() as conn:
        events = conn.execute(
            select(platform_events.c.event_type, platform_events.c.payload).where(
                platform_events.c.project_id == project["id"]
            )
        ).all()
    assert {"request.progress"} <= {row.event_type for row in events}
    # Stage F publishes its own progress line (no percent) from the validation thread; only the agent's is counted.
    agent_lines = [r.payload for r in events if r.event_type == "request.progress" and r.payload["percent"] is not None]
    assert [len(payload["message"]) for payload in agent_lines] == [200]
    assert credential not in json.dumps([row.payload for row in events])
    with app_engine.connect() as conn:
        audited = conn.execute(
            select(audit_events.c.detail, audit_events.c.actor_id, audit_events.c.target_id).where(
                audit_events.c.project_id == project["id"]
            )
        ).all()
    assert audited and credential not in str(audited)
    assert credential not in (tmp_path / "work" / "_activity.log").read_text(encoding="utf-8")


def test_submit_hands_the_stored_change_to_validation(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    source = make_source_repo(tmp_path)
    received: list[ValidationInput] = []
    done = threading.Event()

    def validate(request: ValidationInput) -> None:
        received.append(request)
        done.set()

    queue = queue_for(app_engine, tmp_path / "work", source, frozenset([project["slug"]]), Clock())
    mcp = with_agents(build_mcp(queue, ActivityLog(tmp_path / "work"), app_engine, validate=validate), app_engine)
    args = _create_args(project["slug"], target["key"], "cursor-owner")
    code = call_tool(mcp, "create_request_from_cursor", **args)["code"]
    call_tool(mcp, "claim_request", request_id=code, holder="cursor-owner")
    main_tf = tmp_path / "work" / code / "stack" / "main.tf"
    main_tf.write_bytes(main_tf.read_bytes() + b"# simulated agent edit\n")

    submitted = call_tool(mcp, "submit_code_diff", request_id=code)

    assert submitted["validation"]["status"] == "queued" and done.wait(10)
    assert {"findings", "retries_remaining", "terminal", "next_action"} <= set(submitted)
    (request,) = received
    assert request.request_id == code and request.stack_dir == "."
    assert request.base_sha == git(source, "rev-parse", "HEAD").strip()
    assert request.diff_sha256 == digest(request.patch) and "simulated agent edit" in request.patch


def test_a_stale_session_is_refused_after_another_session_claimed_again(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    clock = Clock()
    queue = queue_for(app_engine, tmp_path / "work", make_source_repo(tmp_path), frozenset([project["slug"]]), clock)
    mcp = with_agents(build_mcp(queue, ActivityLog(tmp_path / "work"), app_engine), app_engine)
    args = _create_args(project["slug"], target["key"], "agent-a")
    code = call_tool(mcp, "create_request_from_cursor", **args)["code"]
    call_tool(mcp, "claim_request", request_id=code, holder="agent-a")
    clock.advance(timedelta(minutes=16))  # agent-a's lease has expired
    call_tool(mcp, "claim_request", request_id=code, holder="agent-b")

    for name in ("heartbeat", "submit_code_diff"):
        with pytest.raises(ToolError, match=NO_HELD_LEASE):
            call_tool(mcp, name, agent="agent-a", request_id=code)
    assert _state(app_engine, code) == "Claimed"
