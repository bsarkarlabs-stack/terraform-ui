"""T-C15: dashboard-origin workflow, end to end through the simulated MCP client (owner addition A1).

Create (REST, dashboard) -> claim -> progress -> submit diff -> CodeReady. A second request: create -> claim ->
progress -> Failed. The agent may not set Completed: only the platform sets it, after validation (a later stage),
so the "complete" branch is checked as a refusal.
"""

from __future__ import annotations

import pytest

from tests.e2e.client import ApiClient, McpToolError, SimulatedAgent, marker_files

pytestmark = [pytest.mark.simulated, pytest.mark.usefixtures("identity")]  # simulated MCP client, not Cursor


def _history_states(detail: dict[str, object]) -> list[str]:
    history = detail["history"]
    assert isinstance(history, list)
    return [str(item["to_state"]) for item in history]


def test_T_C15_dashboard_request_submits_a_diff_to_code_ready(api: ApiClient, agent: SimulatedAgent) -> None:
    created = api.create_request(summary="E2E T-C15 submit path")
    assert created.status_code == 201, created.text
    code = created.json()["code"]
    assert created.json()["origin"] == "dashboard"

    claimed = agent.claim(code)
    assert claimed["state"] == "Claimed"
    assert claimed["request_id"] == code
    progress = agent.progress(code, "Cloned the source (simulated agent)", 20)
    assert progress["recorded"] is True
    agent.edit_workspace(code, marker_files(code))
    submitted = agent.submit_diff(code)
    assert submitted["state"] == "CodeReady"

    detail = api.get_request(code).json()
    assert detail["state"] == "CodeReady"
    assert detail["origin"] == "dashboard"
    # Submit closes the coding lease in the same transaction (LEASE-1): no holder is shown after submit.
    assert detail["lease_holder"] is None
    assert _history_states(detail) == ["Pending", "Claimed", "CodeReady"]

    with pytest.raises(McpToolError):
        agent.call("update_request_status", request_id=code, lease_token=agent.tokens[code], target_state="Completed")


def test_T_C15_dashboard_request_can_be_failed_by_the_agent(api: ApiClient, agent: SimulatedAgent) -> None:
    created = api.create_request(summary="E2E T-C15 fail path")
    assert created.status_code == 201, created.text
    code = created.json()["code"]

    agent.claim(code)
    agent.progress(code, "Starting (simulated agent)", 5)
    failed = agent.fail(code)
    assert failed["state"] == "Failed"

    detail = api.get_request(code).json()
    assert detail["state"] == "Failed"
    assert detail["lease_holder"] is None
    assert _history_states(detail) == ["Pending", "Claimed", "Failed"]

    listed = api.list_requests(state="Failed").json()
    assert any(item["code"] == code for item in listed)
