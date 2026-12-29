"""Stage I multi-process concurrency (SI-1) and the SSE hold rule (SI-10.1).

Covers T-SI-01 to T-SI-04 and T-SI-19. The real checks need two API processes on PostgreSQL 16 (the Compose `tests`
service). The unit suite holds the contract only: each test imports the Stage I helper it needs, so it fails until
that helper is built. No AWS or GitHub calls.
"""

from __future__ import annotations

from datetime import timedelta

import pytest


@pytest.mark.xfail(strict=True, reason="T-SI-01 not implemented")
def test_ten_concurrent_claims_from_two_processes_give_one_winner_and_one_lease() -> None:
    from app.store.coordination import claim_from_processes  # SI-1.2, not built

    outcome = claim_from_processes(request_id="REQ-STAGE-I-01", claims=10, processes=2)
    assert outcome.winners == 1
    assert outcome.leases_opened == 1


@pytest.mark.xfail(strict=True, reason="T-SI-02 not implemented")
def test_clone_removal_in_one_process_never_removes_a_folder_claimed_by_another() -> None:
    from app.store.coordination import run_clone_race  # SI-1.2, not built

    result = run_clone_race(request_id="REQ-STAGE-I-02", processes=2)
    assert result.claimed_folder_removed is False


@pytest.mark.xfail(strict=True, reason="T-SI-03 not implemented")
def test_expired_lease_is_recovered_once_with_two_processes() -> None:
    from app.store.coordination import recover_expired_leases_from_processes  # SI-1.3, not built

    result = recover_expired_leases_from_processes(lease_ttl=timedelta(minutes=15), processes=2)
    assert result.recoveries == 1
    assert result.duplicate_events == 0
    assert result.duplicate_audit_rows == 0


@pytest.mark.xfail(strict=True, reason="T-SI-04 not implemented")
def test_scheduled_discovery_slot_creates_exactly_one_run_with_two_processes() -> None:
    from app.store.coordination import run_scheduled_slot_from_processes  # SI-1.4, not built

    result = run_scheduled_slot_from_processes(slot="2026-12-29T10:00:00Z", processes=2)
    assert result.runs_created == 1


@pytest.mark.xfail(strict=True, reason="T-SI-19 not implemented")
def test_events_held_by_a_long_transaction_are_delivered_in_id_order_after_commit() -> None:
    from app.routers.events_api import EventHoldSimulator  # SI-10.1, not built

    sim = EventHoldSimulator(max_hold=timedelta(seconds=120))
    sim.begin_transaction("tx-old")
    sim.commit_event(event_id=6)  # newer event, committed first
    sim.commit_transaction("tx-old", event_ids=[5])  # older event, committed after the hold starts
    assert sim.delivered_ids() == [5, 6]
    assert sim.max_hold_seconds() is not None
