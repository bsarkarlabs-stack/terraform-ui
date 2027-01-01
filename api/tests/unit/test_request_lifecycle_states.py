"""Master section 10: the whole transition table, so no edge can appear or vanish unnoticed."""

from __future__ import annotations

from app.domain.request_state import CLAIMABLE, RequestState, can_transition

EDGES = {
    "Pending": {"Claimed", "Rejected"},
    "Claimed": {"Pending", "Failed", "CodeReady", "Rejected"},
    "CodeReady": {"NeedsCorrection", "Validated", "Rejected"},
    "NeedsCorrection": {"Claimed", "Rejected"},
    "Validated": {"CodeCommitted"},
    "CodeCommitted": {"Planning"},
    "Planning": {"AwaitingApproval", "Failed"},
    "AwaitingApproval": {"Rejected", "Planning", "Applying"},
    "Applying": {"Verifying", "Failed"},
    "Verifying": {"Completed", "Failed"},
    "Failed": {"Pending"},
    "Completed": set(),
    "Rejected": set(),
}


def test_transition_table_matches_the_master() -> None:
    actual = {s.value: {t.value for t in RequestState if can_transition(s, t)} for s in RequestState}
    assert actual == EDGES


def test_no_new_state_can_be_claimed() -> None:
    assert {s.value for s in CLAIMABLE} == {"Pending", "NeedsCorrection"}
