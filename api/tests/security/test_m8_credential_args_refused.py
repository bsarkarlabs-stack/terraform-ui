"""M8 (E23-1, decisions.md item 18): an agent session credential is refused in every MCP tool argument.

Regression tests for the wiring of app.services.mcp_arg_guard.refuse_session_credential_in_args. On main the guard
exists but no MCP tool or route calls it, so every MCP-level refusal test below fails. That failure is the proof of
the bug. The fix (wiring the guard before any tool body runs, and walking mapping keys) is owned by developer-06.

Rules for this file:
- The credential is built by AgentSessionAuth.issue(), so it has the real format. It is test-only, in memory, never
  logged or written to a file. It is not a real credential.
- The MCP tests use the in-memory store and no database, no git, no AWS, no network.
- Refusal is checked through the MCP tool interface: the call is an error, the text is the guard's fixed refusal, and
  the credential never appears in the reply.
- The existing strict xfail tests in tests/contract/test_mcp_session_binding.py are not changed here.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.services.agent_session_auth import AgentSessionAuth, InMemorySessionStore
from app.services.mcp_arg_guard import SessionCredentialInArgsError, refuse_session_credential_in_args
from app.settings import McpSettings

TOKEN = "test-token-not-a-secret-0123456789"  # noqa: S105 - test fixture, not a real token
LOCAL_BASE = "http://127.0.0.1:8000"
MCP_URL = "/mcp/"
HEADERS = {
    "Accept": "application/json, text/event-stream",
    "Content-Type": "application/json",
    "Authorization": f"Bearer {TOKEN}",
}
# The guard's fixed refusal text (mcp_arg_guard._REFUSAL_MESSAGE). Only this prefix is matched, so a wording change
# inside the sentence after it does not break the tests.
REFUSAL_TEXT = "Session credential refused"

_T0 = datetime(2026, 12, 29, 10, 0, tzinfo=UTC)
# A real-format agent session credential, built by the same code that issues them. Test-only, in memory.
SESSION_CREDENTIAL = (
    AgentSessionAuth(InMemorySessionStore(), clock=lambda: _T0).issue("proj-demo", timedelta(minutes=30)).token
)

# Every tool in mcp_server.py that takes arguments, with a normal, valid-looking value for each argument.
NORMAL_ARGUMENTS: dict[str, dict[str, Any]] = {
    "register_agent": {"project_slug": "proj-demo", "agent_name": "agent-a", "enrollment_code": "ENROLL-TEST-0001"},
    "claim_request": {"request_id": "req-0101", "holder": "agent-a"},
    "get_request_configuration": {"request_id": "req-0101", "lease_token": "lease-test-0001"},
    "heartbeat": {"request_id": "req-0101", "lease_token": "lease-test-0001"},
    "report_progress": {"request_id": "req-0101", "lease_token": "lease-test-0001", "message": "Editing subnet.tf"},
    "get_project_context": {"project_slug": "proj-demo"},
    "create_request_from_cursor": {
        "project_slug": "proj-demo",
        "holder": "agent-a",
        "target_key": "prod-east",
        "operation": "create",
        "resource_type": "aws_subnet",
        "summary": "Create a subnet",
        "configuration": {"cidr_block": "10.0.1.0/24"},
        "idempotency_key": "m8-test-0001",
    },
    "get_aws_inventory": {"project_slug": "proj-demo", "target_key": "prod-east"},
    "get_deployment_result": {"request_id": "req-0101"},
    "get_terraform_schema": {"resource_type": "aws_instance"},
    "update_request_status": {"request_id": "req-0101", "lease_token": "lease-test-0001", "target_state": "Pending"},
    "submit_code_diff": {"request_id": "req-0101", "lease_token": "lease-test-0001"},
    "get_project_stack_context": {"project_slug": "proj-demo"},
    "get_request_stack_directory": {"request_id": "req-0101", "lease_token": "lease-test-0001"},
}

# Tools with no arguments. They cannot carry a credential, but they must still be listed by the server.
NO_ARGUMENT_TOOLS = frozenset({"server_status", "list_pending_requests"})

# The string-typed arguments of each tool. Literal-typed arguments (operation, target_state) cannot hold a free
# credential, and the configuration dict is covered by the nested tests below.
STRING_ARGUMENTS: dict[str, tuple[str, ...]] = {
    "register_agent": ("project_slug", "agent_name", "enrollment_code"),
    "claim_request": ("request_id", "holder"),
    "get_request_configuration": ("request_id", "lease_token"),
    "heartbeat": ("request_id", "lease_token"),
    "report_progress": ("request_id", "lease_token", "message"),
    "get_project_context": ("project_slug",),
    "create_request_from_cursor": (
        "project_slug",
        "holder",
        "target_key",
        "resource_type",
        "summary",
        "idempotency_key",
        "existing_item_id",
    ),
    "get_aws_inventory": ("project_slug", "target_key", "resource_type"),
    "get_deployment_result": ("request_id",),
    "get_terraform_schema": ("resource_type",),
    "update_request_status": ("request_id", "lease_token"),
    "submit_code_diff": ("request_id", "lease_token"),
    "get_project_stack_context": ("project_slug",),
    "get_request_stack_directory": ("request_id", "lease_token"),
}

TOOL_ARGUMENT_PAIRS: list[tuple[str, str]] = [
    (tool, argument) for tool, arguments in STRING_ARGUMENTS.items() for argument in arguments
]


def _settings(tmp_path: Path) -> McpSettings:
    return McpSettings(
        token=TOKEN,
        projects=frozenset({"proj-demo"}),
        work_dir=tmp_path / "work",
        source_repo=None,
        lease_ttl=timedelta(minutes=15),
        seed_demo=True,
    )


def _call(client: TestClient, name: str, arguments: dict[str, Any]) -> tuple[bool, str]:
    """Calls one MCP tool. Returns (is_error, text). The text is the tool's error message or its JSON reply."""
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}}
    response = client.post(MCP_URL, json=body, headers=HEADERS)
    assert response.status_code == 200, response.text
    result = response.json()["result"]
    text = "\n".join(part.get("text", "") for part in result.get("content", []))
    return bool(result.get("isError")), text


def _tool_names(client: TestClient) -> set[str]:
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
    response = client.post(MCP_URL, json=body, headers=HEADERS)
    assert response.status_code == 200, response.text
    tools: list[dict[str, Any]] = response.json()["result"]["tools"]
    return {tool["name"] for tool in tools}


def test_fixture_credential_has_the_real_format_and_the_guard_sees_it() -> None:
    """Control (passes on main): the fixture is a real-format credential, and the pure guard refuses it at the top
    level. Every other test in this file depends on that, so a broken fixture cannot pass them by accident."""
    assert SESSION_CREDENTIAL.startswith("sbe_agent_")
    with pytest.raises(SessionCredentialInArgsError):
        refuse_session_credential_in_args({"value": SESSION_CREDENTIAL})


def test_tool_table_covers_every_registered_tool(tmp_path: Path) -> None:
    """Guard (passes on main when the table is current): a new MCP tool must be added to this file, so it is tested."""
    with TestClient(create_app(_settings(tmp_path)), base_url=LOCAL_BASE) as client:
        names = _tool_names(client)
    assert names == set(NORMAL_ARGUMENTS) | NO_ARGUMENT_TOOLS


# Test 1: a session credential passed as any string tool argument is refused, for every tool that takes arguments.
@pytest.mark.parametrize(("tool", "argument"), TOOL_ARGUMENT_PAIRS, ids=[f"{t}.{a}" for t, a in TOOL_ARGUMENT_PAIRS])
def test_1_session_credential_as_tool_argument_is_refused(tmp_path: Path, tool: str, argument: str) -> None:
    arguments = {**NORMAL_ARGUMENTS[tool], argument: SESSION_CREDENTIAL}
    with TestClient(create_app(_settings(tmp_path)), base_url=LOCAL_BASE) as client:
        is_error, text = _call(client, tool, arguments)
    assert is_error, f"{tool}.{argument}: the credential was accepted"
    assert REFUSAL_TEXT in text, f"{tool}.{argument}: refused for another reason: {text[:120]}"
    assert SESSION_CREDENTIAL not in text


# Test 2: the same credential used as a dict KEY inside a nested argument is refused.
def test_2_session_credential_as_nested_dict_key_is_refused_by_the_guard() -> None:
    """Unit level: the string walk must check mapping keys as well as values (fails on main)."""
    args = {"configuration": {"ingress": {SESSION_CREDENTIAL: "enabled"}}}
    with pytest.raises(SessionCredentialInArgsError):
        refuse_session_credential_in_args(args)


def test_2_session_credential_as_nested_dict_key_is_refused_through_mcp(tmp_path: Path) -> None:
    """MCP level (fails on main): create_request_from_cursor takes a configuration dict, so a nested key reaches it."""
    arguments = {**NORMAL_ARGUMENTS["create_request_from_cursor"]}
    arguments["configuration"] = {"ingress": {SESSION_CREDENTIAL: "enabled"}}
    with TestClient(create_app(_settings(tmp_path)), base_url=LOCAL_BASE) as client:
        is_error, text = _call(client, "create_request_from_cursor", arguments)
    assert is_error, "a credential used as a dict key was accepted"
    assert REFUSAL_TEXT in text, f"refused for another reason: {text[:120]}"
    assert SESSION_CREDENTIAL not in text


# Test 3: a credential inside a list inside a dict is refused.
def test_3_session_credential_in_list_inside_dict_is_refused_through_mcp(tmp_path: Path) -> None:
    """MCP level (fails on main): the guard is not called by the tool, so the nested list is never checked.
    The pure walk already reaches lists (tests/unit/test_mcp_arg_guard.py), so the failure is the missing wiring."""
    arguments = {**NORMAL_ARGUMENTS["create_request_from_cursor"]}
    arguments["configuration"] = {"ingress": {"sources": [SESSION_CREDENTIAL]}}
    with TestClient(create_app(_settings(tmp_path)), base_url=LOCAL_BASE) as client:
        is_error, text = _call(client, "create_request_from_cursor", arguments)
    assert is_error, "a credential inside a list inside a dict was accepted"
    assert REFUSAL_TEXT in text, f"refused for another reason: {text[:120]}"
    assert SESSION_CREDENTIAL not in text


# Test 4: a normal argument value is not refused (guards against over-blocking).
@pytest.mark.parametrize("tool", sorted(NORMAL_ARGUMENTS))
def test_4_normal_arguments_are_not_refused(tmp_path: Path, tool: str) -> None:
    """Each tool may fail for its own reason here (no database in this test). It must not fail as a refusal."""
    with TestClient(create_app(_settings(tmp_path)), base_url=LOCAL_BASE) as client:
        _, text = _call(client, tool, NORMAL_ARGUMENTS[tool])
    assert REFUSAL_TEXT not in text, f"{tool}: a normal argument was refused"


def test_4_normal_nested_arguments_pass_the_guard() -> None:
    """Unit level: normal nested values, including dict keys and lists, are not refused."""
    refuse_session_credential_in_args(
        {
            "configuration": {"ingress": {"cidr_block": "10.0.1.0/24"}, "sources": ["subnet-a", "subnet-b"]},
            "summary": "Create a subnet for the web tier",
        }
    )
