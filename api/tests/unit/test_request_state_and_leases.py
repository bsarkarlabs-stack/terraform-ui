from datetime import UTC, datetime, timedelta

import pytest

from app.domain.leases import LeaseError, acquire, digest, is_expired_claim, renew, require_active
from app.domain.request_state import RequestState, TransitionError, can_transition, transition

T0 = datetime(2026, 12, 28, 10, 0, tzinfo=UTC)
TTL = timedelta(minutes=5)


# ---- T-2.1: request state machine -------------------------------------------------------------


def test_pending_can_be_claimed() -> None:
    assert transition(RequestState.PENDING, RequestState.CLAIMED) == RequestState.CLAIMED


def test_completed_and_rejected_are_terminal() -> None:
    for terminal in (RequestState.COMPLETED, RequestState.REJECTED):
        for target in RequestState:
            assert not can_transition(terminal, target)


def test_cannot_skip_from_pending_to_validated() -> None:
    with pytest.raises(TransitionError):
        transition(RequestState.PENDING, RequestState.VALIDATED)


def test_needs_correction_returns_to_claimed_only_by_authorised_retry() -> None:
    assert can_transition(RequestState.NEEDS_CORRECTION, RequestState.CLAIMED)
    assert not can_transition(RequestState.NEEDS_CORRECTION, RequestState.COMPLETED)


# ---- T-2.2 and T2-01: claims ------------------------------------------------------------------


def test_t2_01_first_claim_succeeds() -> None:
    lease, token = acquire("req-1", RequestState.PENDING, None, "agent-a", T0, TTL)
    assert lease.holder == "agent-a"
    assert token and lease.token_digest == digest(token)


def test_t2_01_second_claim_refused_until_expiry() -> None:
    lease, _ = acquire("req-1", RequestState.PENDING, None, "agent-a", T0, TTL)
    with pytest.raises(LeaseError, match="already claimed"):
        acquire("req-1", RequestState.PENDING, lease, "agent-b", T0 + timedelta(minutes=4), TTL)


def test_t2_01_claim_allowed_after_expiry() -> None:
    lease, _ = acquire("req-1", RequestState.PENDING, None, "agent-a", T0, TTL)
    new_lease, _ = acquire("req-1", RequestState.PENDING, lease, "agent-b", T0 + TTL, TTL)
    assert new_lease.holder == "agent-b"


def test_claim_refused_for_non_claimable_state() -> None:
    with pytest.raises(LeaseError, match="cannot be claimed"):
        acquire("req-1", RequestState.COMPLETED, None, "agent-a", T0, TTL)


# ---- T2-02: expiry returns a claimed request to Pending --------------------------------------


def test_t2_02_expired_claim_is_detected() -> None:
    lease, _ = acquire("req-1", RequestState.PENDING, None, "agent-a", T0, TTL)
    assert not is_expired_claim(RequestState.CLAIMED, lease, T0 + timedelta(minutes=1))
    assert is_expired_claim(RequestState.CLAIMED, lease, T0 + TTL)


def test_t2_02_expiry_path_is_allowed_by_state_machine() -> None:
    assert transition(RequestState.CLAIMED, RequestState.PENDING) == RequestState.PENDING


# ---- T2-03: submit with expired or wrong lease is refused -------------------------------------


def test_t2_03_submit_with_expired_lease_refused() -> None:
    lease, token = acquire("req-1", RequestState.PENDING, None, "agent-a", T0, TTL)
    with pytest.raises(LeaseError, match="expired"):
        require_active(lease, token, T0 + TTL)


def test_t2_03_submit_with_wrong_token_refused() -> None:
    lease, _ = acquire("req-1", RequestState.PENDING, None, "agent-a", T0, TTL)
    with pytest.raises(LeaseError, match="does not match"):
        require_active(lease, "not-the-token", T0 + timedelta(minutes=1))


def test_submit_with_valid_token_accepted() -> None:
    lease, token = acquire("req-1", RequestState.PENDING, None, "agent-a", T0, TTL)
    assert require_active(lease, token, T0 + timedelta(minutes=1)) is lease


def test_renew_extends_only_with_valid_token() -> None:
    lease, token = acquire("req-1", RequestState.PENDING, None, "agent-a", T0, TTL)
    renewed = renew(lease, token, T0 + timedelta(minutes=4), TTL)
    assert renewed.expires_at == T0 + timedelta(minutes=9)
    with pytest.raises(LeaseError):
        renew(lease, "wrong", T0 + timedelta(minutes=4), TTL)
