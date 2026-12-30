"""Stage E, first half (E.1 to E.11): the MCP bearer gate, the refusal audit line, the test-marker setup and the
real-Cursor placeholders. No database, no network, no real credential.

- E.1 (T-E1-01, T-E1-02, E1-3): the shared bearer token is checked before any tool runs; a refused call leaves a
  log line without the token. T-E1-02 documents the gap: no tool checks a per-agent session credential yet (E1-2).
- E.10 (E10-1): the `simulated` and `cursor_real` markers are registered, and `cursor_real` is deselected by default.
- E.11 (E11-1 to E11-4, T-E-real-01 to 03): need the owner's Cursor setup. Marked `cursor_real` and skipped.
"""

from __future__ import annotations

import tomllib
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import McpSettings

API_ROOT = Path(__file__).resolve().parents[2]
TOKEN = "test-token-not-a-secret-0123456789"  # noqa: S105 - test fixture, not a real token
LOCAL_BASE = "http://127.0.0.1:8000"
MCP_URL = "/mcp/"
JSON_HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
TOOLS_LIST = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}


def _settings(tmp_path: Path) -> McpSettings:
    return McpSettings(
        token=TOKEN,
        projects=frozenset({"proj-demo"}),
        work_dir=tmp_path / "work",
        source_repo=None,
        lease_ttl=timedelta(minutes=15),
        seed_demo=True,
    )


def _bearer(token: str) -> dict[str, str]:
    return {**JSON_HEADERS, "Authorization": f"Bearer {token}"}


def _call_body(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": name, "arguments": arguments}}


@pytest.mark.parametrize(
    "headers",
    [
        pytest.param(JSON_HEADERS, id="no-authorization-header"),
        pytest.param(_bearer(""), id="empty-bearer"),
        pytest.param(_bearer(TOKEN + "x"), id="wrong-bearer"),
        pytest.param({**JSON_HEADERS, "Authorization": f"Basic {TOKEN}"}, id="wrong-scheme"),
    ],
)
def test_t_e1_01_call_without_the_shared_token_is_refused_with_401(tmp_path: Path, headers: dict[str, str]) -> None:
    """E1-2 first half and T-E1-01: a call without the MCP bearer token gets 401 before any tool runs."""
    with TestClient(create_app(_settings(tmp_path)), base_url=LOCAL_BASE) as client:
        response = client.post(MCP_URL, json=TOOLS_LIST, headers=headers)
    assert response.status_code == 401
    assert response.json() == {"error": "unauthorized"}


def test_t_e1_01_the_correct_token_reaches_the_tool_list(tmp_path: Path) -> None:
    """The gate is not a blanket refusal: the same request with the right token is served."""
    with TestClient(create_app(_settings(tmp_path)), base_url=LOCAL_BASE) as client:
        response = client.post(MCP_URL, json=TOOLS_LIST, headers=_bearer(TOKEN))
    assert response.status_code == 200
    names = {tool["name"] for tool in response.json()["result"]["tools"]}
    assert {"list_pending_requests", "claim_request", "submit_code_diff"} <= names


@pytest.mark.xfail(strict=True, reason="read-only list tools still need the shared bearer token only")
def test_t_e1_02_every_tool_needs_a_session_credential_not_only_the_shared_token(tmp_path: Path) -> None:
    """T-E1-02 (gap, E1-2). Each agent should also present a valid session credential, and the credential of
    project A must be refused on project B (audited). Today the shared bearer token alone is enough: the tools take
    no session credential and check none. So a call with only the shared token must be refused, and it is not.
    The cross-project refusal of a session credential is covered at the service level by the E.12 tests (T-E12-02).
    """
    with TestClient(create_app(_settings(tmp_path)), base_url=LOCAL_BASE) as client:
        response = client.post(
            MCP_URL,
            json=_call_body("list_pending_requests", {}),
            headers=_bearer(TOKEN),
        )
    assert response.status_code == 200
    assert response.json()["result"]["isError"] is True


def test_e1_3_a_refused_call_is_logged_with_its_outcome_and_never_with_a_token(tmp_path: Path) -> None:
    """E1-3 (log part): a denied MCP call leaves one `refused` line in work/_activity.log. The line carries no
    token, no lease value and no MCP token. The database audit row with outcome `denied` is tested in the db suite."""
    with TestClient(create_app(_settings(tmp_path)), base_url=LOCAL_BASE) as client:
        response = client.post(
            MCP_URL,
            json=_call_body("claim_request", {"request_id": "req-0202", "holder": "agent-a"}),
            headers=_bearer(TOKEN),
        )
    assert response.status_code == 200
    assert response.json()["result"]["isError"] is True

    log = (tmp_path / "work" / "_activity.log").read_text(encoding="utf-8")
    assert "claim_request | req-0202 | agent-a | refused |" in log
    assert TOKEN not in log


def test_e10_1_simulated_and_cursor_real_markers_are_registered_and_real_tests_are_deselected() -> None:
    """E10-1: pytest knows the `simulated` and `cursor_real` markers (--strict-markers), and the default run
    deselects `cursor_real`, so CI never needs the owner's Cursor."""
    config = tomllib.loads((API_ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["pytest"]["ini_options"]
    markers = config["markers"]
    assert any(item.startswith("simulated:") for item in markers)
    assert any(item.startswith("cursor_real:") for item in markers)
    assert "not cursor_real" in config["addopts"]


_REAL = "E.11 needs the owner's Cursor setup (E11-1). Pending until the owner confirms; never run in CI."


@pytest.mark.cursor_real
@pytest.mark.skip(reason=_REAL)
def test_e11_1_owner_opens_terraform_ui_in_cursor_and_the_mcp_status_is_connected() -> None:
    """E11-1: the owner opens `terraform-ui` in Cursor and sees the `sbe-infrastructure` server connected."""


@pytest.mark.cursor_real
@pytest.mark.skip(reason=_REAL)
def test_e11_2_cursor_agent_claims_edits_the_stack_directory_and_submits() -> None:
    """E11-2: the Cursor agent claims a dashboard request, edits the stack directory and submits the diff."""


@pytest.mark.cursor_real
@pytest.mark.skip(reason=_REAL)
def test_e11_3_cursor_instruction_creates_a_cursor_origin_request_visible_on_the_dashboard() -> None:
    """E11-3: an instruction in Cursor creates a cursor-origin request that the dashboard then shows."""


@pytest.mark.cursor_real
@pytest.mark.skip(reason=_REAL)
def test_e11_4_real_test_results_are_recorded_with_the_owners_confirmation() -> None:
    """E11-4: results are recorded in status.md after the owner confirms them. Stage E stays pending until then."""


@pytest.mark.cursor_real
@pytest.mark.skip(reason=_REAL)
def test_t_e_real_01_dashboard_request_to_cursor_to_diff() -> None:
    """T-E-real-01: a dashboard request reaches Cursor, and the diff comes back to the dashboard."""


@pytest.mark.cursor_real
@pytest.mark.skip(reason=_REAL)
def test_t_e_real_02_cursor_request_appears_on_the_dashboard() -> None:
    """T-E-real-02: a request created from Cursor appears on the dashboard with origin cursor."""


@pytest.mark.cursor_real
@pytest.mark.skip(reason=_REAL)
def test_t_e_real_03_stopping_the_agent_leads_to_lease_expiry_not_a_platform_crash() -> None:
    """T-E-real-03: a manual stop of the Cursor agent ends in lease expiry, and the platform keeps running."""
