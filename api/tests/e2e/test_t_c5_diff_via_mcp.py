"""T-C5 (API part): the simulated agent submits a diff through MCP. The diff endpoint returns the changed files and the
diff text, made by the Cursor Agent. The browser part (the diff page) is in
web/e2e/acceptance/t-c5-diff-page.spec.ts.
"""

from __future__ import annotations

import pytest

from tests.e2e.client import ApiClient, SimulatedAgent, marker_files

pytestmark = [pytest.mark.simulated, pytest.mark.usefixtures("identity")]  # simulated MCP client, not Cursor


def test_T_C5_submitted_diff_lists_changed_files_and_the_diff(api: ApiClient, agent: SimulatedAgent) -> None:
    created = api.create_request(summary="E2E T-C5 diff through MCP")
    assert created.status_code == 201, created.text
    code = created.json()["code"]

    agent.claim(code)
    agent.progress(code, "Editing files (simulated agent)", 50)
    agent.edit_workspace(code, marker_files(code))
    submitted = agent.submit_diff(code)
    assert submitted["state"] == "CodeReady"
    assert sorted(submitted["changed_files"]) == ["e2e/marker.tf", "main.tf"]

    response = api.diff(code)
    assert response.status_code == 200, response.text
    diff = response.json()
    assert diff["code"] == code
    assert diff["revision"] == 1
    assert sorted(diff["changed_files"]) == ["e2e/marker.tf", "main.tf"]
    assert f"+# e2e marker {code}" in diff["diff"]
    assert "+++ b/e2e/marker.tf" in diff["diff"]
    assert diff["truncated"] is False
    assert diff["redacted_lines"] == 0
    assert diff["made_by"] == "Cursor Agent"

    assert api.get_request(code).json()["state"] == "CodeReady"


def test_T_C5_request_without_a_submission_has_no_diff_yet(api: ApiClient) -> None:
    created = api.create_request(summary="E2E T-C5 no code yet")
    assert created.status_code == 201, created.text
    code = created.json()["code"]

    diff = api.diff(code)
    assert diff.status_code == 200, diff.text
    body = diff.json()
    assert body["revision"] is None
    assert body["changed_files"] == []
    assert body["diff"] == ""
