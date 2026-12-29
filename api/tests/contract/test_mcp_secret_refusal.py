"""H4 through the MCP tool: a patch with a secret is refused, nothing is stored, and a clean patch still stores.

Real local git repo with MOCK content as the source. The secret value is test-only and built from parts.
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
from app.settings import McpSettings

TOKEN = "test-token-not-a-secret-0123456789"  # noqa: S105 - test fixture, not a real token
MCP_URL = "/mcp/"
HEADERS = {
    "Accept": "application/json, text/event-stream",
    "Content-Type": "application/json",
    "Authorization": f"Bearer {TOKEN}",
}
FAKE_AWS_KEY = "AKIA" + "0" * 16  # test-only, matches the AKIA rule shape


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


def _settings(tmp_path: Path, source: str) -> McpSettings:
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


def test_submit_with_a_secret_is_refused_and_nothing_is_stored(tmp_path: Path, source_repo: Path) -> None:
    work = tmp_path / "work"
    with TestClient(create_app(_settings(tmp_path, str(source_repo))), base_url="http://127.0.0.1:8000") as client:
        _, claimed = _call(client, "claim_request", {"request_id": "req-0101", "holder": "agent-a"})
        clone = work / "req-0101"
        (clone / "subnet.tf").write_text(f'key = "{FAKE_AWS_KEY}"\n', encoding="utf-8")

        is_error, text = _call(
            client, "submit_code_diff", {"request_id": "req-0101", "lease_token": claimed["lease_token"]}
        )

        assert is_error
        assert "aws-access-key-id" in text
        assert FAKE_AWS_KEY not in text
        assert not (work / "_diffs").exists()  # nothing stored

        # The refusal leaves the claim in place, so the agent can remove the value and submit again.
        (clone / "subnet.tf").write_text('resource "aws_subnet" "a" {}\n', encoding="utf-8")
        is_error, submitted = _call(
            client, "submit_code_diff", {"request_id": "req-0101", "lease_token": claimed["lease_token"]}
        )

    assert not is_error
    assert submitted["state"] == "CodeReady"
    assert submitted["diff_ref"] == "_diffs/req-0101.patch"
    stored = (work / "_diffs" / "req-0101.patch").read_text(encoding="utf-8")
    assert "aws_subnet" in stored
    assert FAKE_AWS_KEY not in stored
