"""Stage F structured errors, retry limit and concurrency (phase 02f, F.10): T-F10-01 to T-F10-05.

T-F10-01 (domain part) and T-F10-02 test app/domain/validation_feedback.py and app/domain/validation_retry.py. The
MCP response shape is wired through submit_code_diff. The persisted Failed state, the advisory lock and the minimum
interval are pending.
"""

from __future__ import annotations

import asyncio
import json
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from mcp.server.fastmcp import FastMCP

from app.domain.validation_feedback import FINDING_FIELDS, sanitize_findings
from app.domain.validation_retry import RetryOutcome, RetryReason, decide_retry
from app.mcp_server import build_mcp
from app.services.activity import ActivityLog
from app.services.request_queue import RequestQueue
from app.services.workspace import Workspaces
from app.services.workspace_feedback import FEEDBACK_FIELDS
from app.store.requests import InMemoryRequestStore, demo_records
from tests.mcp_agent_support import StubSession, stub_session  # noqa: F401 - fixture

pending_F10 = pytest.mark.xfail(strict=True, reason="F.10 not implemented")

T0 = datetime(2026, 12, 29, 9, 0, tzinfo=UTC)
PROJECT = "proj-demo"
OWN_REQUEST = "req-0101"


def test_T_F10_01_finding_carries_identifiers_only_and_no_free_text() -> None:
    raw = [
        {
            "finding_code": "format_differs",
            "rule_id": "TF-001",
            "path": "stacks/uat/network/main.tf",
            "line": 3,
            "message_code": "fmt_check_failed",
            "severity": "error",
            "retryable": True,
            "message": "free text that must never be stored",
            "expression": "var.secret_value",
        },
        {
            "finding_code": "bad",
            "rule_id": "TF-002",
            "path": "/abs/main.tf",
            "message_code": "x",
            "severity": "error",
            "retryable": False,
        },
    ]

    feedback = sanitize_findings(raw)

    assert feedback.dropped_count == 1
    assert len(feedback.findings) == 1
    kept = feedback.findings[0].model_dump()
    assert set(kept) == {"finding_code", "rule_id", "path", "line", "message_code", "severity", "retryable"}
    assert "free text" not in repr(feedback)


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(  # noqa: S603 - test helper, list arguments, no shell
        ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid", *args],  # noqa: S607
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
    )


def _decode(raw: Any) -> Any:
    if isinstance(raw, tuple):
        raw = raw[1] if raw[1] is not None else raw[0]
    if isinstance(raw, dict):
        return raw.get("result", raw) if set(raw) == {"result"} else raw
    if isinstance(raw, list) and raw and hasattr(raw[0], "text"):
        decoded = [json.loads(block.text) for block in raw]
        return decoded[0] if len(decoded) == 1 else decoded
    return raw


def _mcp(tmp_path: Path) -> FastMCP:
    repo = tmp_path / "source"
    repo.mkdir()
    (repo / "main.tf").write_text("# MOCK source, no real values\nterraform {}\n", encoding="utf-8")
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "mock source")
    work = tmp_path / "work"
    queue = RequestQueue(
        store=InMemoryRequestStore(demo_records()),
        workspaces=Workspaces(work, str(repo)),
        allowed_projects=frozenset({PROJECT}),
        lease_ttl=timedelta(minutes=15),
        clock=lambda: T0,
    )
    return build_mcp(queue, ActivityLog(work), None)


def test_T_F10_01_mcp_response_shape_follows_domain_model(
    tmp_path: Path,
    stub_session: StubSession,  # noqa: F811 - the fixture
) -> None:
    """submit_code_diff returns the F04 domain shape: findings use validation_feedback fields, plus retries_remaining,
    terminal and next_action. Queued/not_run keeps those keys. No free-text finding field and no lease token.
    """
    assert set(FINDING_FIELDS) == {"finding_code", "rule_id", "path", "line", "message_code", "severity", "retryable"}
    mcp = _mcp(tmp_path)
    stub_session.key = "agent-a"

    def call(name: str, **arguments: Any) -> Any:
        return _decode(asyncio.run(mcp.call_tool(name, arguments)))

    call("claim_request", request_id=OWN_REQUEST, holder="agent-a")
    (tmp_path / "work" / OWN_REQUEST / "subnet.tf").write_text("# MOCK change\n", encoding="utf-8")
    submitted = call("submit_code_diff", request_id=OWN_REQUEST)

    assert submitted["state"] == "CodeReady"
    assert "lease_token" not in submitted
    feedback = submitted["validation"]
    assert isinstance(feedback, dict)
    assert tuple(feedback) == FEEDBACK_FIELDS
    assert feedback["status"] in ("queued", "not_run")
    assert submitted["findings"] == feedback["findings"]
    assert submitted["retries_remaining"] == feedback["retries_remaining"]
    assert submitted["terminal"] is feedback["terminal"]
    assert submitted["next_action"] == feedback["next_action"]
    for item in feedback["findings"]:
        assert set(item) == set(FINDING_FIELDS)
        assert "message" not in item and "hint" not in item


def test_T_F10_02_attempt_beyond_limit_moves_to_failed_with_retry_limit() -> None:
    below = decide_retry(attempts=4, max_attempts=5)
    at_limit = decide_retry(attempts=5, max_attempts=5)

    assert below.outcome is RetryOutcome.CONTINUE
    assert at_limit.outcome is RetryOutcome.FAILED
    assert at_limit.reason is RetryReason.RETRY_LIMIT


def test_T_F10_02_max_attempts_has_no_default() -> None:
    with pytest.raises(TypeError):
        decide_retry(attempts=0)  # type: ignore[call-arg]


@pending_F10
def test_T_F10_02_request_state_becomes_failed_with_retry_limit_reason() -> None:
    """Expected: the request row moves to Failed with reason retry_limit and a validation_runs row is written."""
    raise NotImplementedError("persisted Failed state and validation_runs rows (F10-2) are not written yet")


@pending_F10
def test_T_F10_03_two_concurrent_runs_on_one_stack_are_serialized() -> None:
    """Expected: a PostgreSQL advisory lock keyed by project, target and stack serializes two runs on one stack."""
    raise NotImplementedError("advisory lock (F10-3) is not implemented")


@pending_F10
def test_T_F10_04_runs_on_different_stacks_are_not_blocked() -> None:
    """Expected: two runs on different stack directories both proceed while the advisory lock is held for one."""
    raise NotImplementedError("advisory lock (F10-3) is not implemented")


@pending_F10
def test_T_F10_05_minimum_interval_refused_with_retry_hint() -> None:
    """Expected: a submission sooner than SBE_VALIDATION_MIN_INTERVAL_SECONDS is refused with a retry hint."""
    raise NotImplementedError("minimum interval between submissions (F10-2) is not implemented")
