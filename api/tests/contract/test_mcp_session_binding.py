"""E23 session binding (Stage E, decisions.md item 18): a lease token is never a tool argument or tool output.

The owner rule (29 Dec 2026): lease tokens are sensitive credentials and never enter model-visible content.
Tool arguments, tool outputs, chat context, logs and audit rows are all model-visible or model-adjacent.

Current state, measured on this branch:
- claim_request returns lease_token in its output, and five tools take lease_token as an argument.
  T-E23-01 and T-E23-02 (claim output part) fail for that reason. They are strict xfail until the session
  credential transport exists (E23-1). When the fix lands, a strict xfail that passes is reported as XPASS,
  so the marker must then be removed.
- The activity log and the outputs of the other tools already hold no token. Those guards pass today.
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

CREDENTIAL_ARGUMENTS = frozenset({"lease_token", "session_token", "credential", "token", "secret"})
CLAIM_OUTPUT_XFAIL = "E23-1 open: claim_request still returns lease_token in its output (mcp_server.py claim)"
ARGUMENT_XFAIL = "E23-1 open: lease_token is still a tool argument (heartbeat, report_progress and three more)"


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


@pytest.mark.xfail(strict=True, reason=ARGUMENT_XFAIL)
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


@pytest.mark.xfail(strict=True, reason=CLAIM_OUTPUT_XFAIL)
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
    """Guard (passes today): every logged line of a claim, heartbeat and release is token-free."""
    work = tmp_path / "work"
    with TestClient(create_app(_settings(tmp_path, source_repo)), base_url=LOCAL_BASE) as client:
        _call(client, "claim_request", {"request_id": "req-0101", "holder": "agent-a"})
        (token,) = captured_tokens
        _call(client, "heartbeat", {"request_id": "req-0101", "lease_token": token})
        _call(
            client, "update_request_status", {"request_id": "req-0101", "lease_token": token, "target_state": "Pending"}
        )
    text = (work / "_activity.log").read_text(encoding="utf-8")
    assert "heartbeat | req-0101" in text
    assert token not in text
    assert TOKEN not in text


def test_e23_no_other_tool_output_contains_a_lease_token(
    tmp_path: Path, source_repo: Path, captured_tokens: list[str]
) -> None:
    """Guard (passes today): after the claim, no tool result, success or refusal, carries the issued token."""
    outputs: list[str] = []
    with TestClient(create_app(_settings(tmp_path, source_repo)), base_url=LOCAL_BASE) as client:
        _, claimed = _call(client, "claim_request", {"request_id": "req-0101", "holder": "agent-a"})
        token = captured_tokens[-1]
        calls: list[tuple[str, dict[str, Any]]] = [
            ("server_status", {}),
            ("list_pending_requests", {}),
            ("get_request_configuration", {"request_id": "req-0101", "lease_token": token}),
            ("get_request_configuration", {"request_id": "req-0101", "lease_token": "wrong"}),
            ("heartbeat", {"request_id": "req-0101", "lease_token": token}),
            ("report_progress", {"request_id": "req-0101", "lease_token": token, "message": "Editing subnet.tf"}),
            ("get_terraform_schema", {"resource_type": "aws_instance"}),
            ("get_deployment_result", {"request_id": "req-0101"}),
            ("get_aws_inventory", {"project_slug": "proj-demo", "target_key": "prod-east"}),
            ("submit_code_diff", {"request_id": "req-0101", "lease_token": token}),
        ]
        for name, arguments in calls:
            _, result = _call(client, name, arguments)
            outputs.append(json.dumps(result))
    assert claimed["state"] == "Claimed"
    for output in outputs:
        assert token not in output
