"""M8 (E23): a session credential is refused in any MCP tool argument, as a value or as a mapping key, at any depth.
The refusal happens in the tool-audit wrapper, before the tool runs, and the activity log never holds the credential,
even when the credential was passed as the request id. The credential itself travels in the x-sbe-agent-session
header (E23-1), never as a tool argument.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.services.agent_session_auth import AgentSessionAuth, InMemorySessionStore
from tests.contract.test_mcp_tools import LOCAL_BASE, _call, _settings
from tests.mcp_agent_support import stub_session  # noqa: F401 - fixture

REFUSAL = "Session credential refused in tool arguments."


def _credential() -> str:
    auth = AgentSessionAuth(InMemorySessionStore(), clock=lambda: datetime(2026, 12, 29, 10, 0, tzinfo=UTC))
    return auth.issue("proj-demo", timedelta(minutes=30)).token


CREDENTIAL = _credential()
CREATE_ARGS = {
    "project_slug": "proj-demo",
    "holder": "agent-a",
    "target_key": "prod-east",
    "operation": "create",
    "resource_type": "aws_subnet",
    "summary": "Subnet for the web tier",
    "configuration": {"vpc": "vpc-ref"},
    "idempotency_key": "idem-m8-0001",
}


def test_a_credential_as_a_tool_value_is_refused(tmp_path: Path) -> None:
    with TestClient(create_app(_settings(tmp_path, None)), base_url=LOCAL_BASE) as client:
        is_error, text = _call(client, "get_terraform_schema", {"resource_type": CREDENTIAL})
    assert is_error is True
    assert REFUSAL in text
    assert CREDENTIAL not in text


def test_a_credential_as_a_mapping_key_in_a_nested_argument_is_refused(tmp_path: Path) -> None:
    arguments = CREATE_ARGS | {"configuration": {"tags": [{CREDENTIAL: "web"}]}}
    with TestClient(create_app(_settings(tmp_path, None)), base_url=LOCAL_BASE) as client:
        is_error, text = _call(client, "create_request_from_cursor", arguments)
    assert is_error is True
    assert REFUSAL in text
    assert CREDENTIAL not in text


def test_a_refused_call_is_logged_without_the_credential(tmp_path: Path) -> None:
    work = tmp_path / "work"
    with TestClient(create_app(_settings(tmp_path, None)), base_url=LOCAL_BASE) as client:
        # The credential is in request_id here: the log must not take it from there.
        _call(client, "get_request_configuration", {"request_id": CREDENTIAL})
        _call(client, "get_terraform_schema", {"resource_type": CREDENTIAL})
    log = (work / "_activity.log").read_text(encoding="utf-8")
    assert "refused" in log
    assert "get_request_configuration" in log
    assert CREDENTIAL not in log
    assert CREDENTIAL[:40] not in log


@pytest.mark.usefixtures("stub_session")
def test_ordinary_arguments_still_reach_the_tool(tmp_path: Path) -> None:
    with TestClient(create_app(_settings(tmp_path, None)), base_url=LOCAL_BASE) as client:
        is_error, schema = _call(client, "get_terraform_schema", {"resource_type": "aws_subnet"})
    assert is_error is False
    assert schema["fields"], "a plain argument must still reach the tool and return its form"
