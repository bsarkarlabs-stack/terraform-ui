"""E.17 and F.10 on real PostgreSQL 16: the bounded correction loop under one lease, and the controls it must keep.

The Cursor agent is SIMULATED, and so is the validator worker. Git, PostgreSQL and the MCP tools are real.
"""

from __future__ import annotations

import time
from datetime import timedelta
from functools import partial
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from mcp.server.fastmcp.exceptions import ToolError
from sqlalchemy import Engine, insert

from app import mcp_server
from app.db.schema import stacks
from app.domain.leases import LeaseError, digest
from app.mcp_server import _stored_feedback
from app.services import request_queue
from app.services.validation import (
    FAILED,
    GitError,
    PostgresLedger,
    ValidationInput,
    build_outcome,
    stack_run_lock,
)
from tests.db.correction_loop_support import make_loop
from tests.db.helpers import uid
from tests.db.stage_b_support import GOOD_CONFIG, TTL, make_project, make_target, make_user
from tests.db.test_app_validation_wiring import _call
from tests.db.test_mcp_validation_feedback import _app
from tests.mcp_agent_support import open_session
from tests.validation_support import PASS, STACK, head, make_source, simulated_worker


def test_correction_under_the_same_lease_is_revision_two_and_accepted(app_engine: Engine, tmp_path: Path) -> None:
    loop = make_loop(app_engine, tmp_path)
    before = head(loop.source)
    code = loop.claimed()
    lease = loop.open_leases(code)[0]
    loop.break_stack(code)

    first = loop.submit(code)

    assert (first["outcome"], first["revision_sequence"], first["state"]) == ("validation_failed", 1, "Claimed")
    assert first["validation"]["status"] == "failed"
    assert first["findings"] and first["terminal"] is False and first["retries_remaining"] == 2
    assert first["next_action"] == "correct_and_resubmit"
    assert "lease_token" not in first
    kept = loop.open_leases(code)
    assert [(row.id, row.expires_at) for row in kept] == [(lease.id, lease.expires_at)]  # same lease, not extended

    loop.next_interval()
    loop.repair_stack(code)
    second = loop.submit(code)

    assert (second["outcome"], second["revision_sequence"], second["state"]) == ("accepted", 2, "CodeReady")
    assert second["validation"]["status"] == "not_run"  # accepted is not a pass
    assert second["lease_expires_at"] is None
    assert loop.open_leases(code) == []  # released on completion
    assert [row.sequence for row in loop.revisions(code)] == [1, 2]
    assert [row.status for row in loop.runs(code)] == ["failed"]
    assert loop.request(code).state == "CodeReady"
    with pytest.raises(ToolError):  # the claim was used up
        loop.submit(code)
    assert head(loop.source) == before  # submit never commits


def test_agent_and_dashboard_read_the_same_early_findings(app_engine: Engine, tmp_path: Path) -> None:
    loop = make_loop(app_engine, tmp_path)
    code = loop.claimed()
    loop.break_stack(code)

    result = loop.submit(code)

    assert _stored_feedback(app_engine, code, loop.runs(code)[0].diff_sha256, 3) == result["validation"]


def test_the_same_patch_again_keeps_its_revision_and_uses_an_attempt(app_engine: Engine, tmp_path: Path) -> None:
    loop = make_loop(app_engine, tmp_path)
    code = loop.claimed()
    loop.break_stack(code)
    loop.submit(code)
    loop.next_interval()

    again = loop.submit(code)

    assert (again["outcome"], again["revision_sequence"], again["retries_remaining"]) == ("validation_failed", 1, 1)
    assert len(loop.revisions(code)) == 1
    assert len(loop.runs(code)) == 2


def test_limit_closes_the_request_and_releases_the_lease(app_engine: Engine, tmp_path: Path) -> None:
    loop = make_loop(app_engine, tmp_path, max_attempts=2)
    code = loop.claimed()
    loop.break_stack(code, "MOCK one")
    loop.submit(code)
    loop.next_interval()
    loop.break_stack(code, "MOCK two")

    last = loop.submit(code)

    assert (last["outcome"], last["state"], last["terminal"]) == ("validation_failed", "Failed", True)
    assert last["lease_expires_at"] is None
    assert loop.open_leases(code) == []
    assert not (loop.work / code).exists()
    with pytest.raises(ToolError, match="retry limit"):
        loop.submit(code)
    with pytest.raises(ToolError):
        loop.call("claim_request", request_id=code, holder="cursor-owner")
    assert len(loop.runs(code)) == 2  # the refusals stored nothing


def test_open_lease_after_a_failure_still_expires_and_is_swept(app_engine: Engine, tmp_path: Path) -> None:
    loop = make_loop(app_engine, tmp_path)
    code = loop.create(loop.target())
    _, token = loop.queue.claim(code, "cursor-owner")
    loop.break_stack(code)
    loop.queue.submit_code_diff(code, token)
    assert len(loop.open_leases(code)) == 1
    loop.repair_stack(code)
    loop.clock.advance(TTL + timedelta(seconds=1))

    loop.queue.sweep_all()

    assert loop.request(code).state == "Pending"
    assert loop.open_leases(code) == []
    assert not (loop.work / code).exists()
    with pytest.raises(LeaseError):
        loop.queue.submit_code_diff(code, token)


def test_expired_lease_is_refused_before_any_sweep(app_engine: Engine, tmp_path: Path) -> None:
    loop = make_loop(app_engine, tmp_path)
    code = loop.create(loop.target())
    _, token = loop.queue.claim(code, "cursor-owner")
    loop.break_stack(code)
    loop.queue.submit_code_diff(code, token)
    loop.clock.advance(TTL + timedelta(seconds=1))

    with pytest.raises(LeaseError):
        loop.queue.submit_code_diff(code, token)

    assert (len(loop.revisions(code)), len(loop.runs(code))) == (1, 1)


def test_stale_and_foreign_tokens_are_refused_after_a_failure(app_engine: Engine, tmp_path: Path) -> None:
    loop = make_loop(app_engine, tmp_path)
    # F.4: a second open request on the same stack is refused. The foreign token still comes from another claim.
    code, other = loop.create(loop.target()), loop.create(loop.target())
    _, old = loop.queue.claim(code, "cursor-owner")
    _, foreign = loop.queue.claim(other, "cursor-owner")
    loop.break_stack(code)
    loop.queue.submit_code_diff(code, old)
    loop.next_interval()

    with pytest.raises(LeaseError, match="does not match"):
        loop.queue.submit_code_diff(code, foreign)

    loop.clock.advance(TTL)
    loop.queue.sweep_all()
    loop.queue.claim(code, "cursor-second")
    loop.repair_stack(code)
    with pytest.raises(LeaseError, match="does not match"):
        loop.queue.submit_code_diff(code, old)

    assert (len(loop.revisions(code)), len(loop.runs(code))) == (1, 1)
    assert loop.request(code).state == "Claimed"


def test_another_session_or_project_cannot_use_the_open_claim(app_engine: Engine, tmp_path: Path) -> None:
    loop = make_loop(app_engine, tmp_path)
    code = loop.claimed()
    loop.break_stack(code)
    loop.submit(code)
    loop.next_interval()
    loop.repair_stack(code)

    with pytest.raises(ToolError):
        loop.submit(code, agent="cursor-second")
    stranger = open_session(app_engine, make_project(app_engine)["slug"], "cursor-owner")
    loop.mcp.test_sessions[(loop.project["slug"], "stranger")] = stranger
    with pytest.raises(ToolError):
        loop.submit(code, agent="stranger")

    assert (len(loop.revisions(code)), len(loop.runs(code))) == (1, 1)
    assert loop.submit(code)["outcome"] == "accepted"  # the owner of the claim is not affected


def test_another_project_cannot_learn_that_a_request_hit_the_limit(app_engine: Engine, tmp_path: Path) -> None:
    loop = make_loop(app_engine, tmp_path, max_attempts=1)
    code = loop.claimed()
    loop.break_stack(code)
    loop.submit(code)
    stranger = open_session(app_engine, make_project(app_engine)["slug"], "cursor-owner")
    loop.mcp.test_sessions[(loop.project["slug"], "stranger")] = stranger

    with pytest.raises(ToolError) as refused:
        loop.submit(code, agent="stranger")

    assert "retry limit" not in str(refused.value)


@pytest.mark.parametrize("fault", ["token", "expired", "diff"])
def test_ledger_refuses_a_run_that_does_not_match_the_live_claim(
    app_engine: Engine, tmp_path: Path, fault: str
) -> None:
    loop = make_loop(app_engine, tmp_path)
    code = loop.create(loop.target())
    _, token = loop.queue.claim(code, "cursor-owner")
    loop.break_stack(code)
    stored = loop.queue.submit_code_diff(code, token)
    sha = "0" * 64 if fault == "diff" else str(stored.diff_sha256)
    request = ValidationInput(code, loop.source, "main", head(loop.source), "", sha, STACK)
    outcome = build_outcome(request, FAILED, "pre_init", [], attempt=2, max_attempts=3)
    now = loop.clock() + (TTL if fault == "expired" else timedelta(0))

    with pytest.raises(LeaseError):
        PostgresLedger(app_engine).record_failed(code, digest("wrong" if fault == "token" else token), outcome, now)

    assert len(loop.runs(code)) == 1


def test_early_check_that_cannot_run_is_not_a_pass_and_uses_no_attempt(
    app_engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_: object) -> None:
        raise GitError("simulated")

    monkeypatch.setattr(request_queue, "early_findings", broken)
    loop = make_loop(app_engine, tmp_path)
    code = loop.claimed()
    loop.break_stack(code)

    result = loop.submit(code)

    assert (result["outcome"], result["state"]) == ("accepted", "CodeReady")
    assert result["validation"]["status"] == "not_run"
    assert loop.runs(code) == []


def test_lock_file_change_is_refused_and_not_accepted(app_engine: Engine, tmp_path: Path) -> None:
    loop = make_loop(app_engine, tmp_path)
    code = loop.claimed()
    loop.edit(code, "MOCK lock change", ".terraform.lock.hcl")

    try:
        outcome = loop.submit(code)["outcome"]
    except ToolError:
        outcome = "refused"

    assert outcome in ("refused", "validation_failed")
    assert loop.request(code).state == "Claimed"


def test_busy_stack_is_recorded_as_unavailable_and_never_validated(
    app_engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(mcp_server, "stack_run_lock", partial(stack_run_lock, wait_seconds=0.2))
    started: list[str] = []
    loop = make_loop(app_engine, tmp_path, validate=lambda request: started.append(request.request_id))
    code = loop.claimed()
    loop.edit(code, "MOCK change")

    with stack_run_lock(app_engine, code, STACK):
        assert loop.submit(code)["outcome"] == "accepted"
        deadline = time.monotonic() + 30
        while not loop.runs(code) and time.monotonic() < deadline:
            time.sleep(0.05)

    assert [row.status for row in loop.runs(code)] == ["unavailable"]
    assert started == []
    assert loop.request(code).state not in ("Validated", "CodeCommitted")
    assert PostgresLedger(app_engine).failed_runs(code) == 0


def test_correction_loop_through_the_real_app(
    app_engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """create_app over HTTP MCP: fail, correct under the same claim, then the full (simulated) run commits locally."""
    monkeypatch.setenv("APP_ENV", "local")
    monkeypatch.setenv("SBE_DISCOVERY_MINUTES", "0")
    monkeypatch.setenv(request_queue.MIN_INTERVAL_ENV, "0")
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    viewer = make_user(app_engine, project, "viewer")
    with app_engine.begin() as conn:
        conn.execute(insert(stacks).values(project_id=project["id"], target_id=target["id"], source_dir=STACK))
    source = make_source(tmp_path)
    before = head(source)
    credential = open_session(app_engine, project["slug"], "cursor-owner")

    with _app(app_engine, tmp_path, project["slug"], source, viewer["login"]) as client:
        code = _call(
            client,
            credential,
            "create_request_from_cursor",
            project_slug=project["slug"],
            holder="cursor-owner",
            target_key=target["key"],
            operation="create",
            resource_type="aws_subnet",
            summary="Correction loop",
            configuration=dict(GOOD_CONFIG),
            idempotency_key=f"f4-{uid()}",
        )["code"]
        claimed = _call(client, credential, "claim_request", request_id=code, holder="cursor-owner")
        stack = tmp_path / "work" / claimed["workspace"] / STACK
        (stack / "main.tf").write_bytes(b"# MOCK broken revision\n")
        first = _call(client, credential, "submit_code_diff", request_id=code)
        shown = _report(client, project["slug"], code)
        (stack / "main.tf").write_bytes((source / STACK / "main.tf").read_bytes())
        (stack / "request.tf").write_bytes(b"# MOCK corrected revision\n")
        with simulated_worker(tmp_path / "work", {"base": PASS, "candidate": PASS}):
            second = _call(client, credential, "submit_code_diff", request_id=code)
            deadline = time.monotonic() + 60
            while _report(client, project["slug"], code)["status"] != "passed" and time.monotonic() < deadline:
                time.sleep(0.2)
        final = _report(client, project["slug"], code)

    assert (first["outcome"], first["state"]) == ("validation_failed", "Claimed")
    assert shown == first["validation"]
    assert (second["outcome"], second["revision_sequence"]) == ("accepted", 2)
    assert final["status"] == "passed"
    assert head(source) == before


def _report(client: TestClient, slug: str, code: str) -> dict[str, object]:
    feedback: dict[str, object] = client.get(f"/api/v1/projects/{slug}/requests/{code}/validation").json()["feedback"]
    return feedback
