"""Contract tests for the MCP endpoint at /mcp/ (T2-04 and the fail-closed rule).

The MCP session manager only runs inside the app lifespan, so every test that makes a
real MCP call uses TestClient as a context manager.
"""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

TOKEN = "test-token-not-a-secret-0123456789"  # noqa: S105 - test fixture, not a real token
LOCAL_BASE = "http://127.0.0.1:8000"  # the Host the published port really uses
MCP_URL = "/mcp/"
MCP_HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "contract-test", "version": "0.0.0"},
    },
}


def _post(client: TestClient, body: dict[str, Any], token: str | None) -> Any:
    headers = dict(MCP_HEADERS)
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    return client.post(MCP_URL, json=body, headers=headers)


def test_no_token_configured_refuses_everything(monkeypatch: pytest.MonkeyPatch) -> None:
    # Fail closed: without SBE_MCP_TOKEN in the environment, even a "correct-looking" header is refused.
    monkeypatch.delenv("SBE_MCP_TOKEN", raising=False)
    with TestClient(create_app(), base_url=LOCAL_BASE) as client:
        assert _post(client, INITIALIZE, TOKEN).status_code == 401
        assert _post(client, INITIALIZE, None).status_code == 401


def test_missing_authorization_header_is_401(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SBE_MCP_TOKEN", TOKEN)
    with TestClient(create_app()) as client:
        response = _post(client, INITIALIZE, None)
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert response.json() == {"error": "unauthorized"}


def test_wrong_token_is_401(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SBE_MCP_TOKEN", TOKEN)
    with TestClient(create_app()) as client:
        assert _post(client, INITIALIZE, TOKEN + "x").status_code == 401
        assert _post(client, INITIALIZE, "").status_code == 401


def test_token_must_use_bearer_scheme(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SBE_MCP_TOKEN", TOKEN)
    with TestClient(create_app()) as client:
        response = client.post(
            MCP_URL,
            json=INITIALIZE,
            headers={**MCP_HEADERS, "Authorization": f"Basic {TOKEN}"},
        )
    assert response.status_code == 401


def test_correct_token_initializes_the_sbe_server(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SBE_MCP_TOKEN", TOKEN)
    with TestClient(create_app(), base_url=LOCAL_BASE) as client:
        response = _post(client, INITIALIZE, TOKEN)
    assert response.status_code == 200
    result = response.json()["result"]
    assert result["serverInfo"]["name"] == "sbe-infrastructure"


def test_exposed_tools_are_exactly_the_reviewed_set(monkeypatch: pytest.MonkeyPatch) -> None:
    # Exactly these tools. Adding one means updating this list on purpose, with its own tests (B.5).
    monkeypatch.setenv("SBE_MCP_TOKEN", TOKEN)
    list_tools = {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}
    with TestClient(create_app(), base_url=LOCAL_BASE) as client:
        response = _post(client, list_tools, TOKEN)
    assert response.status_code == 200
    names = sorted(tool["name"] for tool in response.json()["result"]["tools"])
    assert names == sorted(
        [
            "server_status",
            "register_agent",
            "list_pending_requests",
            "claim_request",
            "get_request_configuration",
            "heartbeat",
            "report_progress",
            "submit_code_diff",
            "update_request_status",
            "get_terraform_schema",
            "get_project_context",
            "create_request_from_cursor",
            "get_aws_inventory",
            "get_deployment_result",
            # E.4, read-only and scoped (master 6.1, 6.2 context family): submit accepts changes only under the
            # request's stack directory, so the agent has to be able to read it.
            "get_project_stack_context",
            "get_request_stack_directory",
        ]
    )
    # T-E1-02 / E23-1: the session credential travels in x-sbe-agent-session, never as a tool argument.
    credential_args = {"lease_token", "session_token", "credential", "token", "secret"}
    offending = sorted(
        f"{tool['name']}.{arg}"
        for tool in response.json()["result"]["tools"]
        for arg in tool.get("inputSchema", {}).get("properties", {})
        if arg in credential_args
    )
    assert offending == []


def test_t_e1_02_every_tool_call_needs_a_session_credential(monkeypatch: pytest.MonkeyPatch) -> None:
    """T-E1-02: the shared bearer token alone is not enough. Each reviewed tool refuses a call with no session
    header."""
    monkeypatch.setenv("SBE_MCP_TOKEN", TOKEN)
    headers = {
        **MCP_HEADERS,
        "Authorization": f"Bearer {TOKEN}",
    }
    calls = [
        ("server_status", {}),
        ("list_pending_requests", {}),
        ("claim_request", {"request_id": "req-0101", "holder": "agent-a"}),
        ("get_request_configuration", {"request_id": "req-0101"}),
        ("heartbeat", {"request_id": "req-0101"}),
        ("report_progress", {"request_id": "req-0101", "message": "Editing"}),
        ("get_project_context", {"project_slug": "proj-demo"}),
        (
            "create_request_from_cursor",
            {
                "project_slug": "proj-demo",
                "holder": "agent-a",
                "target_key": "prod-east",
                "operation": "create",
                "resource_type": "aws_subnet",
                "summary": "Session required",
                "configuration": {"vpc_id": "vpc-mock-01"},
                "idempotency_key": "e1-02-session",
            },
        ),
        ("get_aws_inventory", {"project_slug": "proj-demo", "target_key": "prod-east"}),
        ("get_deployment_result", {"request_id": "req-0101"}),
        ("get_terraform_schema", {"resource_type": "aws_subnet"}),
        ("update_request_status", {"request_id": "req-0101", "target_state": "Pending"}),
        ("submit_code_diff", {"request_id": "req-0101"}),
        ("get_project_stack_context", {"project_slug": "proj-demo"}),
        ("get_request_stack_directory", {"request_id": "req-0101"}),
        (
            "register_agent",
            {"project_slug": "proj-demo", "agent_name": "agent-a", "enrollment_code": "not-a-real-code"},
        ),
    ]
    with TestClient(create_app(), base_url=LOCAL_BASE) as client:
        for name, arguments in calls:
            body = {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": name, "arguments": arguments}}
            response = client.post(MCP_URL, json=body, headers=headers)
            assert response.status_code == 200, (name, response.text)
            result = response.json()["result"]
            assert result.get("isError") is True, (name, result)
