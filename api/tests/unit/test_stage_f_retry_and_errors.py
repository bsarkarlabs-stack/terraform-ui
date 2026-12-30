"""Stage F structured errors, retry limit and concurrency (phase 02f, F.10): T-F10-01 to T-F10-05.

T-F10-01 (domain part) and T-F10-02 test app/domain/validation_feedback.py and app/domain/validation_retry.py. The
MCP response shape is wired through submit_code_diff. The persisted Failed state, the advisory lock and the minimum
interval run on real PostgreSQL 16 and are skipped with a reason when no test database is set.
"""

from __future__ import annotations

import asyncio
import json
import subprocess
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from sqlalchemy import Engine, text

from app.config import ConfigError
from app.domain.validation_feedback import FINDING_FIELDS, sanitize_findings
from app.domain.validation_retry import RetryOutcome, RetryReason, decide_retry
from app.mcp_server import build_mcp
from app.services.activity import ActivityLog
from app.services.lifecycle_store import PostgresLifecycleStore
from app.services.request_queue import MIN_INTERVAL_DEFAULT, MIN_INTERVAL_ENV, RequestQueue, minimum_interval
from app.services.validation import ValidationInput, build_outcome
from app.services.workspace import Workspaces
from app.services.workspace_feedback import FEEDBACK_FIELDS
from app.store.requests import InMemoryRequestStore, demo_records
from tests.db.conftest import app_engine, owner_engine  # noqa: F401 - PostgreSQL fixtures, skipped without env
from tests.db.correction_loop_support import make_loop
from tests.mcp_agent_support import StubSession, stub_session  # noqa: F401 - fixture
from tests.validation_support import FIXTURES, STACK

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


def test_T_F10_02_request_state_becomes_failed_with_retry_limit_reason(
    app_engine: Engine,  # noqa: F811 - the fixture
    tmp_path: Path,
) -> None:
    """The request row moves to Failed with reason retry_limit and a validation_results row is written."""
    loop = make_loop(app_engine, tmp_path, max_attempts=1)
    code = loop.claimed()
    loop.break_stack(code)

    loop.submit(code)

    assert loop.request(code).state == "Failed"
    assert [row.status for row in loop.runs(code)] == ["failed"]
    assert loop.validation_audit(code) == [{"state": "failed", "count": 1, "reason": RetryReason.RETRY_LIMIT.value}]


def _waiting_locks(engine: Engine) -> int:
    with engine.connect() as conn:
        return int(
            conn.execute(
                text("SELECT count(*) FROM pg_locks WHERE locktype = 'advisory' AND NOT granted")
            ).scalar_one()
        )


def _until(done: Any, seconds: float = 30) -> bool:
    deadline = time.monotonic() + seconds
    while not done():
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.05)
    return True


def test_T_F10_03_two_concurrent_runs_on_one_stack_are_serialized(
    app_engine: Engine,  # noqa: F811 - the fixture
    tmp_path: Path,
) -> None:
    """F.4 refuses a second open create on the stack. The only remaining legal overlap is a second run of the
    same request: after the first run fails, the request is claimed again and submitted while the first run
    still holds the PostgreSQL advisory lock keyed by project, target and stack. The second run waits.
    """
    steps: list[tuple[str, str]] = []
    contended: list[bool] = []
    recorded: list[bool] = []

    def validate(request: ValidationInput) -> None:
        steps.append(("start", request.request_id))
        if len([step for step in steps if step[0] == "start"]) == 1:
            # Record the failure while this run still holds the stack lock, so the same request can be claimed
            # again and start a second overlapping validation. The first run ends only after that second run waits.
            outcome = build_outcome(
                request,
                "failed",
                "checks",
                [
                    {
                        "finding_code": "format_differs",
                        "rule_id": "TF-001",
                        "path": f"{STACK}/main.tf",
                        "line": 1,
                        "message_code": "fmt_check_failed",
                        "severity": "error",
                    }
                ],
                attempt=1,
                max_attempts=3,
            )
            recorded.append(PostgresLifecycleStore(app_engine).record(request.request_id, outcome))
            contended.append(_until(lambda: _waiting_locks(app_engine) == 1))
        steps.append(("end", request.request_id))

    loop = make_loop(app_engine, tmp_path, validate=validate, interval=timedelta(0))
    target = loop.target()
    code = loop.claimed(target)
    loop.edit(code, f"MOCK {code}")
    assert loop.submit(code)["outcome"] == "accepted"
    assert loop.request(code).stack_id is not None

    with pytest.raises(ToolError, match=rf"stack already has open request {code}"):
        loop.create(target)

    assert _until(lambda: loop.request(code).state == "NeedsCorrection")
    assert recorded == [True]
    loop.call("claim_request", request_id=code, holder="cursor-owner")
    loop.edit(code, f"MOCK {code} correction")
    assert loop.submit(code)["outcome"] == "accepted"

    assert _until(lambda: len(steps) == 4)
    assert contended == [True]
    assert steps == [("start", code), ("end", code), ("start", code), ("end", code)]


def test_T_F10_04_runs_on_different_stacks_are_not_blocked(
    app_engine: Engine,  # noqa: F811 - the fixture
    tmp_path: Path,
) -> None:
    """Two runs on different stack directories both proceed while the advisory lock is held for one."""
    both_inside = threading.Barrier(2)
    met: list[str] = []

    def validate(request: ValidationInput) -> None:
        both_inside.wait(timeout=30)  # passes only when both runs hold their lock at the same time
        met.append(request.stack_dir)

    other = "stacks/app"
    root_file = (FIXTURES / "valid-subnet" / "main.tf").read_bytes()
    loop = make_loop(app_engine, tmp_path, validate=validate, extra={f"{other}/main.tf": root_file})
    for stack in (STACK, other):
        code = loop.claimed(loop.target(stack))
        loop.edit(code, f"MOCK {code}", stack=stack)
        assert loop.submit(code)["outcome"] == "accepted"

    assert _until(lambda: len(met) == 2)
    assert set(met) == {STACK, other}


def test_T_F10_05_minimum_interval_refused_with_retry_hint(
    app_engine: Engine,  # noqa: F811 - the fixture
    tmp_path: Path,
) -> None:
    """A submission sooner than SBE_VALIDATION_MIN_INTERVAL_SECONDS is refused with a retry hint."""
    loop = make_loop(app_engine, tmp_path)
    code = loop.claimed()
    loop.break_stack(code)
    loop.submit(code)
    loop.repair_stack(code)

    with pytest.raises(ToolError, match=r"Retry after \d+ second"):
        loop.submit(code)

    assert (len(loop.revisions(code)), len(loop.runs(code)), len(loop.open_leases(code))) == (1, 1, 1)
    loop.next_interval()
    assert loop.submit(code)["outcome"] == "accepted"


def test_T_F10_05_interval_setting_is_read_from_the_environment() -> None:
    assert minimum_interval({}) == timedelta(seconds=MIN_INTERVAL_DEFAULT)
    assert minimum_interval({MIN_INTERVAL_ENV: "0"}) == timedelta(0)
    assert minimum_interval({MIN_INTERVAL_ENV: "90"}) == timedelta(seconds=90)
    for bad in ("-1", "1.5", "soon", "3601", "99999"):
        with pytest.raises(ConfigError, match=MIN_INTERVAL_ENV):
            minimum_interval({MIN_INTERVAL_ENV: bad})
