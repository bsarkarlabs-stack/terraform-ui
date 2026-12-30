"""Stage I: live events held by a long transaction (SI-10.1), T-SI-19. Moved unchanged from the concurrency tests."""

from __future__ import annotations

from datetime import timedelta

import pytest


@pytest.mark.xfail(strict=True, reason="T-SI-19 not implemented")
def test_events_held_by_a_long_transaction_are_delivered_in_id_order_after_commit() -> None:
    from app.routers.events_api import EventHoldSimulator  # SI-10.1, not built

    sim = EventHoldSimulator(max_hold=timedelta(seconds=120))
    sim.begin_transaction("tx-old")
    sim.commit_event(event_id=6)  # newer event, committed first
    sim.commit_transaction("tx-old", event_ids=[5])  # older event, committed after the hold starts
    assert sim.delivered_ids() == [5, 6]
    assert sim.max_hold_seconds() is not None
