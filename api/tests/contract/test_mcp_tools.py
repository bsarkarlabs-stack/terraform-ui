"""MCP tools end to end with a real local git repo as the source (step 4 and 5 of the test loop).

Covers T2-05 (other project refused), T2-06 (clone removed on success, release and failure),
T2-07 (the platform reads the diff from the clone, nothing is committed), and the token rules.
The source repo is a temporary local repo with MOCK content; no network, no AWS.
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
from app.services import workspace
from app.services.request_queue import NOT_IN_SCOPE
from app.settings import McpSettings
from tests.mcp_agent_support import StubSession, stub_session  # noqa: F401 - fixture

pytestmark = pytest.mark.usefixtures("stub_session")

TOKEN = "test-token-not-a-secret-0123456789"  # noqa: S105 - test fixture, not a real token
LOCAL_BASE = "http://127.0.0.1:8000"
MCP_URL = "/mcp/"
HEADERS = {
    "Accept": "application/json, text/event-stream",
    "Content-Type": "application/json",
    "Authorization": f"Bearer {TOKEN}",
}


def _git(cwd: Path, *args: str) -> str:
    done = subprocess.run(  # noqa: S603 - test helper, list arguments, no shell
        ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid", *args],  # noqa: S607 - git from PATH
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout


@pytest.fixture
def source_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "source"
    repo.mkdir()
    _git(repo, "init", "-q")
    (repo / "main.tf").write_text("# MOCK source, no real values\nterraform {}\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "mock source")
    return repo


def _settings(tmp_path: Path, source: str | None) -> McpSettings:
    return McpSettings(
        token=TOKEN,
        projects=frozenset({"proj-demo"}),
        work_dir=tmp_path / "work",
        source_repo=source,
        lease_ttl=timedelta(minutes=15),
        seed_demo=True,
    )


def _call(client: TestClient, name: str, arguments: dict[str, Any]) -> tuple[bool, Any]:
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}}
    response = client.post(MCP_URL, json=body, headers=HEADERS)
    assert response.status_code == 200, response.text
    result = response.json()["result"]
    if result.get("isError"):
        return True, result["content"][0]["text"]
    structured = result.get("structuredContent")
    if isinstance(structured, dict) and set(structured) == {"result"}:
        return False, structured["result"]
    if isinstance(structured, dict):
        return False, structured
    return False, json.loads(result["content"][0]["text"])


def test_list_shows_only_requests_of_the_allowed_project(tmp_path: Path, source_repo: Path) -> None:
    with TestClient(create_app(_settings(tmp_path, str(source_repo))), base_url=LOCAL_BASE) as client:
        is_error, items = _call(client, "list_pending_requests", {})
    assert not is_error
    assert [item["request_id"] for item in items] == ["req-0101", "req-0303"]


def test_claim_of_another_project_is_refused_with_the_generic_text(tmp_path: Path, source_repo: Path) -> None:
    with TestClient(create_app(_settings(tmp_path, str(source_repo))), base_url=LOCAL_BASE) as client:
        is_error, text = _call(client, "claim_request", {"request_id": "req-0202", "holder": "agent-a"})
        unknown_error, unknown_text = _call(client, "claim_request", {"request_id": "req-9999", "holder": "agent-a"})
    assert is_error and unknown_error
    # FastMCP prefixes tool errors with "Error executing tool <name>: ". The rest must be identical.
    assert text.endswith(NOT_IN_SCOPE)
    assert text == unknown_text


def test_claim_creates_a_clone_and_release_removes_it(tmp_path: Path, source_repo: Path) -> None:
    work = tmp_path / "work"
    with TestClient(create_app(_settings(tmp_path, str(source_repo))), base_url=LOCAL_BASE) as client:
        is_error, claimed = _call(client, "claim_request", {"request_id": "req-0101", "holder": "agent-a"})
        assert not is_error
        assert claimed["state"] == "Claimed"
        assert claimed["workspace"] == "req-0101"
        assert (work / "req-0101" / "main.tf").exists()

        is_error, released = _call(
            client,
            "update_request_status",
            {"request_id": "req-0101", "target_state": "Pending"},
        )
    assert not is_error and released["state"] == "Pending"
    assert not (work / "req-0101").exists()  # T2-06: removed on release


def test_configuration_needs_the_claiming_session(
    tmp_path: Path,
    source_repo: Path,
    stub_session: StubSession,  # noqa: F811 - the fixture
) -> None:
    with TestClient(create_app(_settings(tmp_path, str(source_repo))), base_url=LOCAL_BASE) as client:
        _call(client, "claim_request", {"request_id": "req-0101", "holder": "agent-a"})
        ok_error, config = _call(client, "get_request_configuration", {"request_id": "req-0101"})
        stub_session.key = "stub-session-b"
        bad_error, _ = _call(client, "get_request_configuration", {"request_id": "req-0101"})
    assert not ok_error and config["configuration"]["cidr_block"] == "10.10.3.0/24"
    assert bad_error


def test_submit_reads_the_change_from_the_clone_and_commits_nothing(
    tmp_path: Path, source_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    work = tmp_path / "work"
    source_head = _git(source_repo, "rev-parse", "HEAD")
    git_commands: list[str] = []
    real_run_git = workspace._run_git

    def recording_run_git(args: list[str], cwd: Path | None = None) -> str:
        git_commands.append(args[0])
        return real_run_git(args, cwd)

    monkeypatch.setattr(workspace, "_run_git", recording_run_git)
    with TestClient(create_app(_settings(tmp_path, str(source_repo))), base_url=LOCAL_BASE) as client:
        _, claimed = _call(client, "claim_request", {"request_id": "req-0101", "holder": "agent-a"})
        clone = work / "req-0101"
        (clone / "subnet.tf").write_text("# MOCK change\n", encoding="utf-8")
        is_error, submitted = _call(client, "submit_code_diff", {"request_id": "req-0101"})
    assert not is_error
    assert submitted["state"] == "CodeReady"
    assert submitted["changed_files"] == ["subnet.tf"]
    assert submitted["diff_ref"] == "_diffs/req-0101.patch"
    assert "MOCK change" in (work / "_diffs" / "req-0101.patch").read_text(encoding="utf-8")
    assert "diff" in git_commands and not {"commit", "push"} & set(git_commands)  # nothing committed (T-2.7)
    assert _git(source_repo, "rev-parse", "HEAD") == source_head
    assert _git(source_repo, "status", "--porcelain", "--untracked-files=all") == ""
    assert not clone.exists()  # the submit closes the lease, so the disposable clone is removed (E5-1)


def test_failed_status_removes_the_clone(tmp_path: Path, source_repo: Path) -> None:
    work = tmp_path / "work"
    with TestClient(create_app(_settings(tmp_path, str(source_repo))), base_url=LOCAL_BASE) as client:
        _, claimed = _call(client, "claim_request", {"request_id": "req-0101", "holder": "agent-a"})
        is_error, failed = _call(
            client,
            "update_request_status",
            {"request_id": "req-0101", "target_state": "Failed"},
        )
    assert not is_error and failed["state"] == "Failed"
    assert not (work / "req-0101").exists()  # T2-06: removed on failure


def test_agent_cannot_set_states_it_does_not_own(tmp_path: Path, source_repo: Path) -> None:
    with TestClient(create_app(_settings(tmp_path, str(source_repo))), base_url=LOCAL_BASE) as client:
        _, claimed = _call(client, "claim_request", {"request_id": "req-0101", "holder": "agent-a"})
        is_error, _ = _call(
            client,
            "update_request_status",
            {"request_id": "req-0101", "target_state": "Validated"},
        )
    assert is_error  # the tool's Literal type refuses any state other than Pending or Failed


def test_clone_failure_leaves_no_folder_and_request_stays_pending(tmp_path: Path) -> None:
    work = tmp_path / "work"
    missing = str(tmp_path / "no-such-repo")
    with TestClient(create_app(_settings(tmp_path, missing)), base_url=LOCAL_BASE) as client:
        is_error, text = _call(client, "claim_request", {"request_id": "req-0101", "holder": "agent-a"})
        _, pending = _call(client, "list_pending_requests", {})
    assert is_error
    assert "Git failed" in text or "Git could not run" in text
    assert not (work / "req-0101").exists()  # T2-06: nothing left after a failed clone
    assert [item["request_id"] for item in pending] == ["req-0101", "req-0303"]


def test_schema_tool_returns_the_form_of_an_enabled_type_only(tmp_path: Path, source_repo: Path) -> None:
    with TestClient(create_app(_settings(tmp_path, str(source_repo))), base_url=LOCAL_BASE) as client:
        ok_error, form = _call(client, "get_terraform_schema", {"resource_type": "aws_instance"})
        blocked_error, _ = _call(client, "get_terraform_schema", {"resource_type": "aws_iam_role"})
        bad_error, _ = _call(client, "get_terraform_schema", {"resource_type": "aws_x; rm -rf /"})
    assert not ok_error
    assert {f["name"] for f in form["fields"]} >= {"ami", "instance_type", "subnet_id"}
    assert blocked_error and bad_error  # T2-07 spirit: the agent reads only what the owner enabled


def test_every_call_is_logged_for_cursor_without_the_token(tmp_path: Path, source_repo: Path) -> None:
    # Visibility: each MCP call adds one line to work/_activity.log (owner keeps it open in Cursor).
    # The lease token and the diff never go into the log.
    work = tmp_path / "work"
    with TestClient(create_app(_settings(tmp_path, str(source_repo))), base_url=LOCAL_BASE) as client:
        _call(client, "claim_request", {"request_id": "req-0202", "holder": "agent-a"})
        _, claimed = _call(client, "claim_request", {"request_id": "req-0101", "holder": "agent-a"})
        _call(
            client,
            "update_request_status",
            {"request_id": "req-0101", "target_state": "Pending"},
        )
    text = (work / "_activity.log").read_text(encoding="utf-8")
    assert "claim_request | req-0202 | agent-a | refused |" in text
    assert "claim_request | req-0101 | agent-a | ok | state=Claimed" in text
    assert "update_request_status | req-0101 | - | ok | state=Pending" in text
    assert "lease_token" not in text
    assert TOKEN not in text
