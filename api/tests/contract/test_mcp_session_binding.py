"""E23 session binding (Stage E, decisions.md item 18): a lease token is never a tool argument or tool output.

The owner rule (29 Dec 2026): lease tokens are sensitive credentials and never enter model-visible content.
The MCP process holds each lease token for the session that claimed (E23-1). The session check itself is stubbed here;
tests/db/test_mcp_session_credential.py covers it on PostgreSQL.
"""

from __future__ import annotations

import json
import subprocess
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.services.request_queue import RequestQueue
from app.settings import McpSettings
from tests.contract.test_mcp_tools import HEADERS, LOCAL_BASE, MCP_URL, TOKEN, _call
from tests.mcp_agent_support import StubSession, stub_session  # noqa: F401 - fixture

pytestmark = pytest.mark.usefixtures("stub_session")

CREDENTIAL_ARGUMENTS = frozenset({"lease_token", "session_token", "credential", "token", "secret"})


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(  # noqa: S603 - test helper, list arguments, no shell
        ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid", *args],  # noqa: S607 - git from PATH
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
    )


@pytest.fixture
def source_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "source"
    repo.mkdir()
    _git(repo, "init", "-q")
    (repo / "main.tf").write_text("# MOCK source, no real values\nterraform {}\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "mock source")
    return repo


@pytest.fixture
def captured_tokens(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Records every lease token the queue issues, so the tests can look for it in tool output and logs.

    The spy sits at the queue, not in the tool, so it works whatever the tool returns."""
    issued: list[str] = []
    original = RequestQueue.claim

    def spy(self: RequestQueue, request_id: str, holder: str, source: str = "cursor_manual") -> Any:
        record, token = original(self, request_id, holder, source=source)
        issued.append(token)
        return record, token

    monkeypatch.setattr(RequestQueue, "claim", spy)
    return issued


def _settings(tmp_path: Path, source: Path) -> McpSettings:
    return McpSettings(
        token=TOKEN,
        projects=frozenset({"proj-demo"}),
        work_dir=tmp_path / "work",
        source_repo=str(source),
        lease_ttl=timedelta(minutes=15),
        seed_demo=True,
    )


def _tools(client: TestClient) -> list[dict[str, Any]]:
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
    response = client.post(MCP_URL, json=body, headers=HEADERS)
    assert response.status_code == 200, response.text
    tools: list[dict[str, Any]] = response.json()["result"]["tools"]
    return tools


def test_t_e23_01_a_credential_is_refused_as_a_tool_argument(tmp_path: Path, source_repo: Path) -> None:
    """T-E23-01: no tool accepts a credential as an argument. The schema is the contract the model sees."""
    with TestClient(create_app(_settings(tmp_path, source_repo)), base_url=LOCAL_BASE) as client:
        tools = _tools(client)
    offending = sorted(
        f"{tool['name']}.{arg}"
        for tool in tools
        for arg in tool.get("inputSchema", {}).get("properties", {})
        if arg in CREDENTIAL_ARGUMENTS
    )
    assert offending == []


def test_t_e23_02_credential_absent_from_claim_output_and_activity_log(
    tmp_path: Path, source_repo: Path, captured_tokens: list[str]
) -> None:
    """T-E23-02: the issued token is absent from the claim output and from work/_activity.log."""
    work = tmp_path / "work"
    with TestClient(create_app(_settings(tmp_path, source_repo)), base_url=LOCAL_BASE) as client:
        is_error, claimed = _call(client, "claim_request", {"request_id": "req-0101", "holder": "agent-a"})
    assert not is_error
    (token,) = captured_tokens
    assert token not in json.dumps(claimed)
    assert token not in (work / "_activity.log").read_text(encoding="utf-8")


def test_e23_activity_log_never_holds_a_lease_token(
    tmp_path: Path, source_repo: Path, captured_tokens: list[str]
) -> None:
    """Every logged line of a claim, heartbeat and release is token-free."""
    work = tmp_path / "work"
    with TestClient(create_app(_settings(tmp_path, source_repo)), base_url=LOCAL_BASE) as client:
        _call(client, "claim_request", {"request_id": "req-0101", "holder": "agent-a"})
        (token,) = captured_tokens
        _call(client, "heartbeat", {"request_id": "req-0101"})
        _call(client, "update_request_status", {"request_id": "req-0101", "target_state": "Pending"})
    text = (work / "_activity.log").read_text(encoding="utf-8")
    assert "heartbeat | req-0101" in text
    assert token not in text
    assert TOKEN not in text


def test_e23_no_other_tool_output_contains_a_lease_token(
    tmp_path: Path, source_repo: Path, captured_tokens: list[str]
) -> None:
    """After the claim, no tool result, success or refusal, carries the issued token."""
    outputs: list[str] = []
    with TestClient(create_app(_settings(tmp_path, source_repo)), base_url=LOCAL_BASE) as client:
        _, claimed = _call(client, "claim_request", {"request_id": "req-0101", "holder": "agent-a"})
        token = captured_tokens[-1]
        calls: list[tuple[str, dict[str, Any]]] = [
            ("server_status", {}),
            ("list_pending_requests", {}),
            ("get_request_configuration", {"request_id": "req-0101"}),
            ("heartbeat", {"request_id": "req-0101"}),
            ("report_progress", {"request_id": "req-0101", "message": "Editing subnet.tf"}),
            ("get_terraform_schema", {"resource_type": "aws_instance"}),
            ("get_deployment_result", {"request_id": "req-0101"}),
            ("get_aws_inventory", {"project_slug": "proj-demo", "target_key": "prod-east"}),
            ("submit_code_diff", {"request_id": "req-0101"}),
        ]
        for name, arguments in calls:
            _, result = _call(client, name, arguments)
            outputs.append(json.dumps(result))
    assert claimed["state"] == "Claimed"
    for output in outputs:
        assert token not in output
