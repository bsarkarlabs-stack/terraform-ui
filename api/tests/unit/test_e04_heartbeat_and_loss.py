"""T-E04 pure rules: heartbeat health and the recovery timeline checks. No database and no app.main import.

The database path (committed events, row counts, restart) is in tests/db/test_agent_loss_e04.py and needs PostgreSQL 16.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.services.agent_loss import TimelineEvent, check_timeline, count_by_type
from app.services.heartbeat import (
    CLOSED,
    CONNECTED,
    LOST,
    STALE,
    heartbeat_is_fresh,
    heartbeat_state,
    sweep_cutoff,
    validate_timeout,
)

NOW = datetime(2026, 12, 31, 12, 0, 0, tzinfo=UTC)
TIMEOUT = timedelta(seconds=120)
REQUEST = uuid.UUID("11111111-1111-4111-8111-111111111111")
SESSION = uuid.UUID("22222222-2222-4222-8222-222222222222")
OTHER_SESSION = uuid.UUID("33333333-3333-4333-8333-333333333333")
ATTEMPT_1 = uuid.UUID("44444444-4444-4444-8444-444444444444")
ATTEMPT_2 = uuid.UUID("55555555-5555-4555-8555-555555555555")


def test_t_e04_hb_01_active_session_inside_the_timeout_is_connected() -> None:
    assert heartbeat_state("active", NOW - timedelta(seconds=30), NOW, TIMEOUT) == CONNECTED


def test_t_e04_hb_02_silent_active_session_is_stale_until_the_sweep_marks_it_lost() -> None:
    assert heartbeat_state("active", NOW - timedelta(seconds=121), NOW, TIMEOUT) == STALE


def test_t_e04_hb_03_boundary_is_inclusive_and_one_microsecond_later_is_stale() -> None:
    assert heartbeat_state("active", NOW - TIMEOUT, NOW, TIMEOUT) == CONNECTED
    assert heartbeat_state("active", NOW - TIMEOUT - timedelta(microseconds=1), NOW, TIMEOUT) == STALE


def test_t_e04_hb_04_stored_lost_and_closed_win_over_the_clock() -> None:
    fresh = NOW - timedelta(seconds=1)
    assert heartbeat_state("lost", fresh, NOW, TIMEOUT) == LOST
    assert heartbeat_state("closed", fresh, NOW, TIMEOUT) == CLOSED


def test_t_e04_hb_05_unknown_status_is_refused_not_guessed() -> None:
    with pytest.raises(ValueError, match="unknown session status"):
        heartbeat_state("busy", NOW, NOW, TIMEOUT)


def test_t_e04_hb_06_timeout_range_matches_configuration() -> None:
    assert validate_timeout(timedelta(seconds=10)) == timedelta(seconds=10)
    assert validate_timeout(timedelta(seconds=3600)) == timedelta(seconds=3600)
    for bad in (timedelta(seconds=9), timedelta(seconds=3601)):
        with pytest.raises(ValueError, match="between 10 and 3600"):
            validate_timeout(bad)


def test_t_e04_hb_07_naive_timestamps_are_refused() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        heartbeat_state("active", datetime(2026, 12, 31, 12, 0), NOW, TIMEOUT)


@pytest.mark.parametrize("offset_seconds", [0, 60, 120, 121, 600])
def test_t_e04_hb_08_freshness_agrees_with_the_state_and_the_sweep_cutoff(offset_seconds: int) -> None:
    last = NOW - timedelta(seconds=offset_seconds)
    fresh = heartbeat_is_fresh(last, NOW, TIMEOUT)
    assert fresh == (heartbeat_state("active", last, NOW, TIMEOUT) == CONNECTED)
    # The sweep marks a session lost when last_heartbeat_at < cutoff. That is exactly the stale set.
    assert fresh == (not last < sweep_cutoff(NOW, TIMEOUT))


def _event(
    event_id: int,
    event_type: str,
    *,
    session: uuid.UUID | None = None,
    attempt: uuid.UUID | None = None,
    request: uuid.UUID = REQUEST,
) -> TimelineEvent:
    return TimelineEvent(
        event_id=event_id,
        event_type=event_type,
        request_id=request,
        agent_session_id=session,
        job_attempt_id=attempt,
        created_at=NOW + timedelta(seconds=event_id),
    )


def _lost_then_reclaimed() -> list[TimelineEvent]:
    return [
        _event(10, "request.claimed", session=SESSION, attempt=ATTEMPT_1),
        _event(11, "attempt.started", session=SESSION, attempt=ATTEMPT_1),
        _event(12, "agent.lost", session=SESSION),
        _event(13, "lease.expired", attempt=ATTEMPT_1),
        _event(14, "request.retry_queued"),
        _event(15, "request.claimed", session=OTHER_SESSION, attempt=ATTEMPT_2),
        _event(16, "attempt.started", session=OTHER_SESSION, attempt=ATTEMPT_2),
        _event(17, "request.diff_submitted", session=OTHER_SESSION, attempt=ATTEMPT_2),
    ]


def test_t_e04_tl_01_the_expected_loss_and_reclaim_timeline_has_no_violation() -> None:
    assert check_timeline(_lost_then_reclaimed()) == []


def test_t_e04_tl_02_event_ids_must_be_unique_and_increasing() -> None:
    events = _lost_then_reclaimed()
    events[3] = _event(11, "lease.expired", attempt=ATTEMPT_1)  # repeats an earlier id
    assert any("not strictly increasing" in problem for problem in check_timeline(events))


def test_t_e04_tl_03_one_agent_lost_per_session() -> None:
    doubled = [
        _event(10, "request.claimed", session=SESSION, attempt=ATTEMPT_1),
        _event(11, "attempt.started", session=SESSION, attempt=ATTEMPT_1),
        _event(12, "agent.lost", session=SESSION),
        _event(13, "agent.lost", session=SESSION),
    ]
    assert any("second agent.lost" in problem for problem in check_timeline(doubled))
    two_sessions = [
        doubled[0],
        doubled[1],
        _event(12, "agent.lost", session=SESSION),
        _event(13, "agent.lost", session=OTHER_SESSION),
    ]
    assert check_timeline(two_sessions) == []


def test_t_e04_tl_04_a_second_lease_expiry_for_one_attempt_is_a_violation() -> None:
    events = [*_lost_then_reclaimed()[:4], _event(14, "lease.expired", attempt=ATTEMPT_1)]
    assert any("second lease.expired" in problem for problem in check_timeline(events))


def test_t_e04_tl_05_retry_without_an_expiry_is_a_violation() -> None:
    events = [_event(10, "request.claimed", session=SESSION, attempt=ATTEMPT_1), _event(11, "request.retry_queued")]
    assert any("without a lease.expired" in problem for problem in check_timeline(events))


def test_t_e04_tl_06_a_diff_after_expiry_without_a_new_attempt_is_a_violation() -> None:
    events = _lost_then_reclaimed()[:5]
    events.append(_event(18, "request.diff_submitted", session=SESSION, attempt=ATTEMPT_1))
    assert any("no new attempt" in problem for problem in check_timeline(events))


def test_t_e04_tl_07_counts_are_per_type_and_sorted() -> None:
    counts = count_by_type(_lost_then_reclaimed())
    assert counts == {
        "agent.lost": 1,
        "attempt.started": 2,
        "lease.expired": 1,
        "request.claimed": 2,
        "request.diff_submitted": 1,
        "request.retry_queued": 1,
    }
    assert list(counts) == sorted(counts)
