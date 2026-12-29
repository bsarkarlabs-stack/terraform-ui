"""T-C16: Cursor-origin workflow, end to end through the simulated MCP client (owner addition A1).

create_request_from_cursor -> claim -> progress -> submit diff -> the request is visible on the dashboard API with
origin "cursor". The simulated client stands in for Cursor. It is not a real Cursor connection (Stage E).
"""

from __future__ import annotations

import pytest

from tests.e2e.client import ApiClient, SimulatedAgent, marker_files, new_key, subnet_configuration

pytestmark = [pytest.mark.simulated, pytest.mark.usefixtures("identity")]  # simulated MCP client, not Cursor


def test_T_C16_cursor_request_is_created_claimed_submitted_and_visible_on_the_dashboard_api(
    api: ApiClient, agent: SimulatedAgent
) -> None:
    key = new_key("cursor-t-c16")
    configuration = subnet_configuration()
    summary = "E2E T-C16 cursor origin"

    created = agent.create_from_cursor(summary=summary, idempotency_key=key, configuration=configuration)
    assert created["created"] is True
    assert created["origin"] == "cursor"
    assert created["state"] == "Pending"
    code = created["code"]

    replay = agent.create_from_cursor(summary=summary, idempotency_key=key, configuration=configuration)
    assert replay["code"] == code, "the same idempotency key must return the same request"
    assert replay["created"] is False

    listed = api.list_requests().json()
    row = next((item for item in listed if item["code"] == code), None)
    assert row is not None, "the Cursor request is not in the dashboard list"
    assert row["origin"] == "cursor"
    assert row["state"] == "Pending"

    agent.claim(code)
    agent.progress(code, "Editing files (simulated agent)", 60)
    agent.edit_workspace(code, marker_files(code))
    submitted = agent.submit_diff(code)
    assert submitted["state"] == "CodeReady"

    detail = api.get_request(code).json()
    assert detail["origin"] == "cursor"
    assert detail["state"] == "CodeReady"
    assert detail["summary"] == summary

    diff = api.diff(code).json()
    assert diff["revision"] == 1
    assert diff["made_by"] == "Cursor Agent"
    assert f"+# e2e marker {code}" in diff["diff"]

    after = next(item for item in api.list_requests().json() if item["code"] == code)
    assert after["state"] == "CodeReady"
    assert after["origin"] == "cursor"
