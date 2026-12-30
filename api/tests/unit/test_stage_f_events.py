"""Stage F events, restart recovery and log excerpts (phase 02f, F.12): T-F12-01 to T-F12-03.

The Stage F migration is numbered 0010 (0009 is now membership grant). It is not written yet, so the event-type
migration check is pending. T-F12-03 detection of a secret-shaped value in a log line uses app/domain/secret_check.py;
the capped and recorded excerpt is pending.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.domain.secret_check import secret_rules_in

MIGRATIONS = Path(__file__).resolve().parents[2] / "migrations" / "versions"
FAKE_AWS_KEY = "AKIA" + "0123456789ABCDEF"

pending_F12 = pytest.mark.xfail(strict=True, reason="F.12 not implemented")


@pending_F12
def test_T_F12_01_validation_events_arrive_in_order_including_a_retry() -> None:
    """Expected: request.validation_started, request.validation_failed, request.validation_started and
    request.validation_finished arrive in that order on the request history, including the retry."""
    raise NotImplementedError("validation events (F12-1) are not written yet")


@pending_F12
def test_T_F12_01_migration_0010_adds_the_validation_event_types() -> None:
    matches = sorted(MIGRATIONS.glob("0010_*.py"))

    assert matches, "Stage F migration 0010 is not written yet"
    assert "request.validation_started" in matches[0].read_text(encoding="utf-8")


@pending_F12
def test_T_F12_02_restart_during_run_marks_interrupted_and_removes_workspace() -> None:
    """Expected: a validation_runs row still running at startup becomes interrupted, its workspace is removed and
    the request returns to CodeReady with the attempt counted."""
    raise NotImplementedError("restart recovery (F12-3) is not built yet")


def test_T_F12_03_secret_shaped_value_in_a_log_line_is_detected() -> None:
    log_line = f"terraform validate: token={FAKE_AWS_KEY} unexpected"

    # "token=<value>" is also a labelled assignment, so both rules report it (as test_source_sanitizer expects).
    assert secret_rules_in(log_line) == ("aws-access-key-id", "labelled-secret-assignment")


@pending_F12
def test_T_F12_03_log_excerpt_is_capped_and_has_no_secret_value() -> None:
    """Expected: the dashboard excerpt is capped in length and any secret-shaped value is redacted before storage."""
    raise NotImplementedError("log excerpt capping and redaction (F12-2) are not built yet")
