"""D-043: withdrawal of an eligible request. The rules are pure; the queue test uses the in-memory store."""

from __future__ import annotations

import pytest

from app.domain.leases import LeaseError
from app.domain.request_state import WITHDRAWABLE, RequestState, TransitionError, can_transition
from tests.unit.test_request_queue import (  # noqa: F401  (fixtures)
    FakeClock,
    FakeWorkspaces,
    clock,
    queue,
    workspaces,
)

PROJECT = "proj-demo"


def test_withdrawable_states_are_exactly_the_four_eligible_ones() -> None:
    assert frozenset(
        {RequestState.PENDING, RequestState.CLAIMED, RequestState.NEEDS_CORRECTION, RequestState.CODE_READY}
    ) == WITHDRAWABLE


@pytest.mark.parametrize("source", sorted(WITHDRAWABLE, key=str))
def test_each_withdrawable_state_can_move_to_rejected(source: RequestState) -> None:
    assert can_transition(source, RequestState.REJECTED)


@pytest.mark.parametrize(
    "source",
    [RequestState.VALIDATED, RequestState.CODE_COMMITTED, RequestState.PLANNING, RequestState.APPLYING],
)
def test_states_past_code_review_cannot_be_withdrawn(source: RequestState) -> None:
    assert not can_transition(source, RequestState.REJECTED)


def test_claimed_request_is_withdrawn_and_the_agent_is_refused_afterwards(queue, clock, workspaces) -> None:  # noqa: F811
    _, token = queue.claim("req-0101", "agent-a")
    saved = queue.withdraw("req-0101", PROJECT)
    assert saved.state == RequestState.REJECTED
    assert saved.lease is None
    assert workspaces.removed == ["req-0101"]
    with pytest.raises(LeaseError):
        queue.heartbeat("req-0101", token)


def test_pending_request_is_withdrawn_and_cannot_be_claimed(queue, workspaces) -> None:  # noqa: F811
    saved = queue.withdraw("req-0101", PROJECT)
    assert saved.state == RequestState.REJECTED
    with pytest.raises(Exception):
        queue.claim("req-0101", "agent-a")


def test_withdrawal_from_another_project_is_refused_as_not_found(queue) -> None:  # noqa: F811
    from app.services.request_queue import ScopeError

    with pytest.raises(ScopeError):
        queue.withdraw("req-0101", "some-other-project")


def test_a_request_past_code_review_is_refused_with_its_state_named(queue) -> None:  # noqa: F811
    record = queue._store.get("req-0101")
    assert record is not None
    # Move to a state the rules forbid to withdraw; the store is in-memory, so this is a direct write for the test.
    queue._store.put(record.with_changes(state=RequestState.VALIDATED))  # type: ignore[attr-defined]
    with pytest.raises(TransitionError, match="Validated request cannot be withdrawn"):
        queue.withdraw("req-0101", PROJECT)
