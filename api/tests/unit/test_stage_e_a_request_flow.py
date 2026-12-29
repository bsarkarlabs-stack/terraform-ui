"""Stage E, first half (E.2, E.7, E.8): the simulated Cursor flow through the MCP tools, with the in-memory store, a
real local Git source and an injected clock. No database and no real Cursor (E.10 `simulated`).

- E.2 (T-E2-01 to T-E2-03): list, claim, read the configuration, edit the clone, submit to CodeReady; a second claim
  is refused while the lease is active; a request outside the agent's project is refused.
- E.7 (E7-1, E7-2, T-E7-03): progress and heartbeat need the lease token; a heartbeat never extends the lease; a late
  submit with the token of an earlier lease is refused after the request was claimed again.
- E.8 (T-E8-01 file part, T-E8-03 record part): the submitted patch is written under work/_diffs/ with its SHA-256,
  and the patch text is not kept on the request record. The code_revisions row and the event/audit checks need the
  database and are in test_stage_e_a_db_*.py.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import subprocess
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from app.mcp_server import build_mcp
from app.services.activity import ActivityLog
from app.services.request_queue import NOT_IN_SCOPE, RequestQueue
from app.services.workspace import Workspaces
from app.store.requests import InMemoryRequestStore, demo_records

T0 = datetime(2026, 12, 29, 9, 0, tzinfo=UTC)
TTL = timedelta(minutes=15)
PROJECT = "proj-demo"
OTHER_PROJECT_REQUEST = "req-0202"
OWN_REQUEST = "req-0101"
MOCK_CHANGE = "# MOCK change for stage e a\n"


class Clock:
    def __init__(self) -> None:
        self.now = T0

    def __call__(self) -> datetime:
        return self.now

    def advance(self, delta: timedelta) -> None:
        self.now = self.now + delta


def _git(cwd: Path, *args: str) -> None:
    # Test helper: fixed git arguments written here, never user input.
    subprocess.run(  # noqa: S603 - test helper, list arguments, no shell
        ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid", *args],  # noqa: S607
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
    )


def _source(root: Path) -> Path:
    repo = root / "source"
    repo.mkdir()
    (repo / "main.tf").write_text("# MOCK source, no real values\nterraform {}\n", encoding="utf-8")
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "mock source")
    return repo


@dataclass
class Harness:
    mcp: FastMCP
    store: InMemoryRequestStore
    clock: Clock
    work: Path

    def call(self, name: str, **arguments: Any) -> Any:
        """Call one MCP tool the way Cursor does. A refusal raises ToolError."""
        raw = asyncio.run(self.mcp.call_tool(name, arguments))
        return _decode(raw)


def _decode(raw: Any) -> Any:
    if isinstance(raw, tuple):  # (content blocks, structured result)
        raw = raw[1] if raw[1] is not None else raw[0]
    if isinstance(raw, dict):
        return raw.get("result", raw) if set(raw) == {"result"} else raw
    if isinstance(raw, list) and raw and hasattr(raw[0], "text"):
        decoded = [json.loads(block.text) for block in raw]
        return decoded[0] if len(decoded) == 1 else decoded
    return raw


@pytest.fixture
def harness(tmp_path: Path) -> Harness:
    clock = Clock()
    store = InMemoryRequestStore(demo_records())
    work = tmp_path / "work"
    queue = RequestQueue(
        store=store,
        workspaces=Workspaces(work, str(_source(tmp_path))),
        allowed_projects=frozenset({PROJECT}),
        lease_ttl=TTL,
        clock=clock,
    )
    mcp = build_mcp(queue, ActivityLog(work), None)
    return Harness(mcp=mcp, store=store, clock=clock, work=work)


def _claim(h: Harness, request_id: str, holder: str) -> dict[str, Any]:
    claimed: dict[str, Any] = h.call("claim_request", request_id=request_id, holder=holder)
    return claimed


def test_t_e2_01_full_flow_reaches_code_ready(harness: Harness) -> None:
    """E2-2 and E2-3, T-E2-01: list, claim, read the configuration, edit the clone, submit. The request is CodeReady
    and the changed file list is the one the platform read from the clone."""
    pending = [item["request_id"] for item in harness.call("list_pending_requests")]
    assert pending == ["req-0101", "req-0303"]  # own project only; req-0202 belongs to another project

    claimed = _claim(harness, OWN_REQUEST, "agent-a")
    assert claimed["state"] == "Claimed"
    token = claimed["lease_token"]

    configuration = harness.call("get_request_configuration", request_id=OWN_REQUEST, lease_token=token)
    assert configuration["configuration"]["vpc_id"] == "vpc-mock-01"

    (harness.work / OWN_REQUEST / "subnet.tf").write_text(MOCK_CHANGE, encoding="utf-8")
    submitted = harness.call("submit_code_diff", request_id=OWN_REQUEST, lease_token=token)
    assert submitted["state"] == "CodeReady"
    assert submitted["changed_files"] == ["subnet.tf"]


def test_t_e2_02_second_claim_is_refused_while_the_first_lease_is_active(harness: Harness) -> None:
    """T-E2-02: a second agent cannot claim a request that another agent holds. The MCP tool refuses it with a tool
    error, and the first holder keeps the lease. (The HTTP 409 status is a REST concern and is not tested here.)"""
    first = _claim(harness, OWN_REQUEST, "agent-a")

    with pytest.raises(ToolError, match="cannot be claimed"):
        _claim(harness, OWN_REQUEST, "agent-b")

    assert harness.store.get(OWN_REQUEST).lease.holder == "agent-a"  # type: ignore[union-attr]
    assert harness.call("get_request_configuration", request_id=OWN_REQUEST, lease_token=first["lease_token"])


def test_t_e2_03_claim_by_an_agent_outside_the_project_is_refused_like_an_unknown_id(harness: Harness) -> None:
    """T-E2-03: a request of another project is refused with the same message as an unknown id, so ids cannot be
    probed. Nothing is claimed."""
    with pytest.raises(ToolError, match=NOT_IN_SCOPE):
        _claim(harness, OTHER_PROJECT_REQUEST, "agent-a")
    with pytest.raises(ToolError, match=NOT_IN_SCOPE):
        _claim(harness, "req-9999", "agent-a")

    assert harness.store.get(OTHER_PROJECT_REQUEST).lease is None  # type: ignore[union-attr]


def test_e7_1_progress_and_heartbeat_need_the_lease_and_progress_is_recorded(harness: Harness) -> None:
    """E7-1: report_progress writes one request.progress event with its message. A line over 200 characters is
    refused. The progress text carries no code or secret, only the short message."""
    token = _claim(harness, OWN_REQUEST, "agent-a")["lease_token"]

    reported = harness.call(
        "report_progress", request_id=OWN_REQUEST, lease_token=token, message="Clone ready, editing stack", percent=40
    )
    assert reported["recorded"] is True
    assert reported["state"] == "Claimed"

    with pytest.raises(ToolError):
        harness.call("report_progress", request_id=OWN_REQUEST, lease_token=token, message="x" * 201)

    assert harness.store.events == [
        (OWN_REQUEST, "request.progress", "agent-a", {"message": "Clone ready, editing stack", "percent": 40})
    ]


def test_e7_2_a_heartbeat_never_extends_the_lease(harness: Harness) -> None:
    """E7-2: a heartbeat updates the session only. The lease expiry stays where the claim put it, so once the TTL
    has passed without a renewal, the request is claimable again."""
    claimed = _claim(harness, OWN_REQUEST, "agent-a")
    token = claimed["lease_token"]

    harness.clock.advance(timedelta(minutes=10))
    beat = harness.call("heartbeat", request_id=OWN_REQUEST, lease_token=token)
    assert beat["lease_expires_at"] == claimed["lease_expires_at"]

    harness.clock.advance(timedelta(minutes=6))  # 16 minutes after the claim: past the 15 minute TTL
    assert [item["request_id"] for item in harness.call("list_pending_requests")] == ["req-0101", "req-0303"]
    with pytest.raises(ToolError):
        harness.call("heartbeat", request_id=OWN_REQUEST, lease_token=token)


def test_t_e7_03_late_submit_with_the_old_lease_is_refused_after_the_request_was_claimed_again(
    harness: Harness,
) -> None:
    """T-E7-03: agent A's lease expires, agent B claims the request, and A then submits with its old token. The
    submit is refused, the request stays with B, and no diff is stored. The database store also fences the epoch."""
    old_token = _claim(harness, OWN_REQUEST, "agent-a")["lease_token"]
    harness.clock.advance(TTL + timedelta(seconds=1))

    new_token = _claim(harness, OWN_REQUEST, "agent-b")["lease_token"]
    assert new_token != old_token

    with pytest.raises(ToolError):
        harness.call("submit_code_diff", request_id=OWN_REQUEST, lease_token=old_token)

    record = harness.store.get(OWN_REQUEST)
    assert record is not None
    assert record.state.value == "Claimed"
    assert record.lease is not None and record.lease.holder == "agent-b"
    assert not (harness.work / "_diffs" / f"{OWN_REQUEST}.patch").exists()


def test_t_e8_01_submitted_patch_is_written_with_its_hash_and_not_kept_on_the_record(harness: Harness) -> None:
    """E8-1 (file part) and T-E8-03 (record part): the patch goes to work/_diffs/<request>.patch. The record keeps its
    file name, the changed files and the SHA-256 of the patch, never the patch text."""
    token = _claim(harness, OWN_REQUEST, "agent-a")["lease_token"]
    (harness.work / OWN_REQUEST / "subnet.tf").write_text(MOCK_CHANGE, encoding="utf-8")

    harness.call("submit_code_diff", request_id=OWN_REQUEST, lease_token=token)

    patch_file = harness.work / "_diffs" / f"{OWN_REQUEST}.patch"
    patch = patch_file.read_text(encoding="utf-8")
    assert "stage e a" in patch
    record = harness.store.get(OWN_REQUEST)
    assert record is not None
    assert record.diff_ref == f"_diffs/{OWN_REQUEST}.patch"
    assert record.diff_sha256 == hashlib.sha256(patch.encode("utf-8")).hexdigest()
    assert record.changed_files == ("subnet.tf",)
    assert "stage e a" not in repr(record)
