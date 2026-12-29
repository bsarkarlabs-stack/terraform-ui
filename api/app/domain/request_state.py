"""Request state machine (T-2.1). Pure rules, no I/O. The allowed transitions are the only ones the code may use."""

from __future__ import annotations

from enum import StrEnum


class RequestState(StrEnum):
    PENDING = "Pending"
    CLAIMED = "Claimed"
    CODE_READY = "CodeReady"
    NEEDS_CORRECTION = "NeedsCorrection"
    VALIDATED = "Validated"
    COMPLETED = "Completed"
    FAILED = "Failed"
    REJECTED = "Rejected"


class TransitionError(ValueError):
    """Raised for a state change that the rules do not allow. The message is safe to show."""


_ALLOWED: dict[RequestState, frozenset[RequestState]] = {
    RequestState.PENDING: frozenset({RequestState.CLAIMED, RequestState.REJECTED}),
    RequestState.CLAIMED: frozenset({RequestState.CODE_READY, RequestState.PENDING, RequestState.FAILED}),
    RequestState.CODE_READY: frozenset({RequestState.VALIDATED, RequestState.NEEDS_CORRECTION}),
    RequestState.NEEDS_CORRECTION: frozenset({RequestState.CLAIMED, RequestState.REJECTED}),
    RequestState.VALIDATED: frozenset({RequestState.COMPLETED, RequestState.FAILED}),
    RequestState.FAILED: frozenset({RequestState.PENDING}),
    RequestState.COMPLETED: frozenset(),
    RequestState.REJECTED: frozenset(),
}

# States in which a lease may be taken (a claim). NeedsCorrection is an authorised retry.
CLAIMABLE: frozenset[RequestState] = frozenset({RequestState.PENDING, RequestState.NEEDS_CORRECTION})


def can_transition(source: RequestState, target: RequestState) -> bool:
    return target in _ALLOWED[source]


def transition(source: RequestState, target: RequestState) -> RequestState:
    if not can_transition(source, target):
        raise TransitionError(f"Cannot change request state from {source.value} to {target.value}.")
    return target
