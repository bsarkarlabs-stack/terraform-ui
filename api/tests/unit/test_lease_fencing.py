"""Stage E.16 lease renewal and fencing (T-E16-01 to T-E16-04), pure decision functions, no I/O."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from app.domain.lease_fencing import (
    ExpiryOutcome,
    FencedLease,
    RenewalDecision,
    RenewalPolicy,
    RenewalRefusal,
    decide_renewal,
    expiry_outcome,
    next_epoch,
    start_lease,
)
from app.domain.request_state import RequestState

T0 = datetime(2026, 12, 29, 9, 0, tzinfo=UTC)
TTL = timedelta(minutes=15)
MAX_LIFETIME = timedelta(hours=2)
HOLDER = "session-a"
TOKEN = "token-current"  # noqa: S105 - test fixture, not a real token
POLICY = RenewalPolicy(ttl=TTL, max_lifetime=MAX_LIFETIME, max_renewals=None)


def _lease(policy: RenewalPolicy = POLICY, epoch: int = 1, token: str = TOKEN) -> FencedLease:
    return start_lease("req-1", HOLDER, token, epoch, T0, policy)


def _renew(
    lease: FencedLease | None,
    *,
    now: datetime,
    holder: str = HOLDER,
    epoch: int = 1,
    token: str = TOKEN,
    policy: RenewalPolicy = POLICY,
) -> RenewalDecision:
    return decide_renewal(lease, holder=holder, epoch=epoch, token=token, now=now, policy=policy)


# ---- policy and epochs --------------------------------------------------------------------------


def test_policy_refuses_non_positive_limits() -> None:
    with pytest.raises(ValueError):
        RenewalPolicy(ttl=timedelta(0), max_lifetime=MAX_LIFETIME, max_renewals=None)
    with pytest.raises(ValueError):
        RenewalPolicy(ttl=TTL, max_lifetime=timedelta(seconds=-1), max_renewals=None)
    with pytest.raises(ValueError):
        RenewalPolicy(ttl=TTL, max_lifetime=MAX_LIFETIME, max_renewals=-1)


def test_next_epoch_counts_each_claim() -> None:
    assert next_epoch(None) == 1
    assert next_epoch(4) == 5
    with pytest.raises(ValueError):
        next_epoch(-1)


def test_lease_stores_only_the_token_digest() -> None:
    lease = _lease()
    assert lease.token_digest != TOKEN
    assert TOKEN not in repr(lease)


def test_start_lease_expires_after_the_shorter_of_ttl_and_cap() -> None:
    short_cap = RenewalPolicy(ttl=TTL, max_lifetime=timedelta(minutes=5), max_renewals=None)
    assert start_lease("req-1", HOLDER, TOKEN, 1, T0, short_cap).expires_at == T0 + timedelta(minutes=5)
    assert _lease().expires_at == T0 + TTL


# ---- T-E16-01: renewal with the current token and epoch extends the lease -----------------------


def test_t_e16_01_renewal_with_current_holder_epoch_and_token_extends_the_lease() -> None:
    lease = _lease()
    now = T0 + timedelta(minutes=10)
    decision = _renew(lease, now=now)
    assert decision.allowed is True
    renewed = decision.lease
    assert renewed is not None
    assert renewed.expires_at == now + TTL
    assert renewed.renewals == 1
    assert renewed.epoch == lease.epoch
    assert renewed.token_digest == lease.token_digest


def test_renewal_never_moves_the_expiry_backwards() -> None:
    lease = _lease()
    decision = _renew(lease, now=T0 + timedelta(minutes=1))
    renewed = decision.lease
    assert renewed is not None
    assert renewed.expires_at >= lease.expires_at


# ---- T-E16-02: stale epoch refused -------------------------------------------------------------


def test_t_e16_02_stale_epoch_is_refused_and_the_lease_is_unchanged() -> None:
    lease = _lease(epoch=2)
    for stale in (1, 3):
        decision = _renew(lease, now=T0 + timedelta(minutes=1), epoch=stale)
        assert decision.allowed is False
        assert decision.refusal == RenewalRefusal.STALE_EPOCH
        assert decision.lease is None


def test_wrong_holder_is_refused() -> None:
    decision = _renew(_lease(), now=T0 + timedelta(minutes=1), holder="session-b")
    assert decision.refusal == RenewalRefusal.HOLDER_MISMATCH


def test_wrong_token_is_refused() -> None:
    decision = _renew(_lease(), now=T0 + timedelta(minutes=1), token="token-old")  # noqa: S106 - test fixture, not a real token
    assert decision.refusal == RenewalRefusal.TOKEN_MISMATCH


def test_missing_lease_is_refused() -> None:
    decision = _renew(None, now=T0)
    assert decision.refusal == RenewalRefusal.NO_LEASE


def test_expired_lease_is_refused_at_its_expiry_instant() -> None:
    lease = _lease()
    just_before = T0 + TTL - timedelta(seconds=1)
    assert _renew(lease, now=just_before).allowed is True
    decision = _renew(lease, now=T0 + TTL)
    assert decision.refusal == RenewalRefusal.EXPIRED


# ---- T-E16-03: renewal after the cap refused; bounded count --------------------------------------


def test_t_e16_03_renewal_after_the_lifetime_cap_is_refused() -> None:
    lease = _lease()
    decision = _renew(lease, now=T0 + MAX_LIFETIME)
    assert decision.allowed is False
    assert decision.refusal == RenewalRefusal.LIFETIME_CAP


def test_renewal_extension_is_clipped_to_the_lifetime_cap() -> None:
    policy = RenewalPolicy(ttl=TTL, max_lifetime=MAX_LIFETIME, max_renewals=None)
    lease = _lease(policy)
    now = T0 + MAX_LIFETIME - timedelta(minutes=2)
    # Keep the lease alive until just before the cap, then renew: the new expiry is the cap, not now + ttl.
    lease = replace_expiry(lease, now + timedelta(minutes=1))
    decision = _renew(lease, now=now, policy=policy)
    renewed = decision.lease
    assert renewed is not None
    assert renewed.expires_at == T0 + MAX_LIFETIME


def test_renewal_count_bound_is_enforced_when_the_caller_sets_one() -> None:
    policy = RenewalPolicy(ttl=TTL, max_lifetime=MAX_LIFETIME, max_renewals=2)
    lease = _lease(policy)
    now = T0
    for expected in (1, 2):
        now = now + timedelta(minutes=1)
        decision = _renew(lease, now=now, policy=policy)
        lease = decision.lease
        assert lease is not None
        assert lease.renewals == expected
    refused = _renew(lease, now=now + timedelta(minutes=1), policy=policy)
    assert refused.refusal == RenewalRefusal.RENEWAL_LIMIT


def test_no_count_bound_when_the_caller_passes_none() -> None:
    lease = _lease()
    now = T0
    for _ in range(20):
        now = now + timedelta(minutes=1)
        decision = _renew(lease, now=now)
        assert decision.allowed is True
        lease = decision.lease
        assert lease is not None


# ---- T-E16-04: idle session's lease expires without renewal -------------------------------------


def test_t_e16_04_idle_claim_requeues_when_its_lease_expires() -> None:
    lease = _lease()
    assert expiry_outcome(RequestState.CLAIMED, lease, T0 + TTL - timedelta(seconds=1), POLICY) == ExpiryOutcome.KEEP
    assert expiry_outcome(RequestState.CLAIMED, lease, T0 + TTL, POLICY) == ExpiryOutcome.REQUEUE


def test_claim_past_the_lifetime_cap_requeues_even_if_renewed_recently() -> None:
    lease = replace_expiry(_lease(), T0 + MAX_LIFETIME + timedelta(minutes=5))
    assert expiry_outcome(RequestState.CLAIMED, lease, T0 + MAX_LIFETIME, POLICY) == ExpiryOutcome.REQUEUE


def test_claimed_request_without_lease_requeues() -> None:
    assert expiry_outcome(RequestState.CLAIMED, None, T0, POLICY) == ExpiryOutcome.REQUEUE


# ---- CodeReady: the lease is closed, never requeued ---------------------------------------------


def test_code_ready_with_expired_lease_closes_the_lease_and_is_not_requeued() -> None:
    lease = _lease()
    outcome = expiry_outcome(RequestState.CODE_READY, lease, T0 + TTL, POLICY)
    assert outcome == ExpiryOutcome.CLOSE_LEASE
    assert outcome != ExpiryOutcome.REQUEUE


def test_code_ready_past_the_lifetime_cap_closes_the_lease_and_is_not_requeued() -> None:
    lease = replace_expiry(_lease(), T0 + MAX_LIFETIME + timedelta(minutes=5))
    outcome = expiry_outcome(RequestState.CODE_READY, lease, T0 + MAX_LIFETIME, POLICY)
    assert outcome == ExpiryOutcome.CLOSE_LEASE


def test_code_ready_with_active_lease_or_no_lease_is_kept() -> None:
    assert expiry_outcome(RequestState.CODE_READY, _lease(), T0, POLICY) == ExpiryOutcome.KEEP
    assert expiry_outcome(RequestState.CODE_READY, None, T0, POLICY) == ExpiryOutcome.KEEP


def replace_expiry(lease: FencedLease, expires_at: datetime) -> FencedLease:
    return replace(lease, expires_at=expires_at)
