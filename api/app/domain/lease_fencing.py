"""Lease renewal and fencing (Stage E.16). Pure decision functions: no I/O, the clock is passed in.

Terms follow app.domain.leases (holder, token digest, expiry). This module adds what E.16 needs on top:
- A fencing epoch. Every new claim of a request takes the next epoch, so a stale agent that still holds an old
  epoch is refused, even if its token is otherwise valid.
- renew_lease: extends the lease only when holder, fencing epoch and lease token all match and the lease is not
  expired. A heartbeat never extends a lease, and nothing here assumes background heartbeats (E16-3).
- Renewal count and total lifetime are bounded by a RenewalPolicy the caller supplies. No default is invented here.
- Expiry outcome: a Claimed request goes back to Pending (the caller applies the attempt limit). A CodeReady request
  keeps its state and its revisions; only its lease is closed. It is never requeued.
"""

from __future__ import annotations

import hmac
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import StrEnum

from app.domain.leases import digest
from app.domain.request_state import RequestState


class RenewalRefusal(StrEnum):
    NO_LEASE = "no_lease"
    HOLDER_MISMATCH = "holder_mismatch"
    STALE_EPOCH = "stale_epoch"
    TOKEN_MISMATCH = "token_mismatch"  # noqa: S105 - refusal code, not a secret
    LIFETIME_CAP = "lifetime_cap"
    EXPIRED = "expired"
    RENEWAL_LIMIT = "renewal_limit"


class ExpiryOutcome(StrEnum):
    KEEP = "keep"  # nothing to close: the lease is active, or there is no lease
    REQUEUE = "requeue"  # a Claimed request lost its lease: back to Pending
    CLOSE_LEASE = "close_lease"  # the lease is closed and the state is kept (CodeReady, or any other state)


@dataclass(frozen=True)
class RenewalPolicy:
    """Limits supplied by the caller. Every field is required; nothing here has a default.

    ttl: how far one renewal moves the expiry forward (the lease TTL, 15 min in the platform).
    max_lifetime: the cap on the total lease duration counted from the claim (SBE_LEASE_MAX_HOURS).
    max_renewals: the cap on renewal count. None means no count bound, and the caller must pass it explicitly.
    """

    ttl: timedelta
    max_lifetime: timedelta
    max_renewals: int | None

    def __post_init__(self) -> None:
        if self.ttl <= timedelta(0):
            raise ValueError("ttl must be positive")
        if self.max_lifetime <= timedelta(0):
            raise ValueError("max_lifetime must be positive")
        if self.max_renewals is not None and self.max_renewals < 0:
            raise ValueError("max_renewals must not be negative")


@dataclass(frozen=True)
class FencedLease:
    """A lease with its fencing epoch. Only the token digest is stored, never the token."""

    request_id: str
    holder: str
    token_digest: str
    epoch: int
    claimed_at: datetime
    expires_at: datetime
    renewals: int


@dataclass(frozen=True)
class RenewalDecision:
    allowed: bool
    lease: FencedLease | None  # the renewed lease when allowed, otherwise None
    refusal: RenewalRefusal | None  # the reason when refused, otherwise None


def next_epoch(previous: int | None) -> int:
    """Fencing epoch for a new claim: one more than the request's last epoch, or 1 for its first claim."""
    if previous is None:
        return 1
    if previous < 0:
        raise ValueError("previous epoch must not be negative")
    return previous + 1


def lifetime_end(lease: FencedLease, policy: RenewalPolicy) -> datetime:
    """The instant after which the lease can no longer be renewed, counted from the claim."""
    return lease.claimed_at + policy.max_lifetime


def start_lease(
    request_id: str,
    holder: str,
    token: str,
    epoch: int,
    now: datetime,
    policy: RenewalPolicy,
) -> FencedLease:
    """A new lease from a claim. The token is hashed here and is not kept; the caller shows it once."""
    first_expiry = now + min(policy.ttl, policy.max_lifetime)
    return FencedLease(
        request_id=request_id,
        holder=holder,
        token_digest=digest(token),
        epoch=epoch,
        claimed_at=now,
        expires_at=first_expiry,
        renewals=0,
    )


def _refuse(reason: RenewalRefusal) -> RenewalDecision:
    return RenewalDecision(allowed=False, lease=None, refusal=reason)


def decide_renewal(
    lease: FencedLease | None,
    *,
    holder: str,
    epoch: int,
    token: str,
    now: datetime,
    policy: RenewalPolicy,
) -> RenewalDecision:
    """Decide one renew_lease call. Checks run in this order, and the first failing check decides the refusal:
    lease present, holder, fencing epoch, token, lifetime cap, expiry, renewal count.

    A renewal extends expires_at to now + ttl, but never past the lifetime cap and never backwards.
    """
    if lease is None:
        return _refuse(RenewalRefusal.NO_LEASE)
    if lease.holder != holder:
        return _refuse(RenewalRefusal.HOLDER_MISMATCH)
    if epoch != lease.epoch:
        return _refuse(RenewalRefusal.STALE_EPOCH)
    if not hmac.compare_digest(lease.token_digest, digest(token)):
        return _refuse(RenewalRefusal.TOKEN_MISMATCH)
    cap_at = lifetime_end(lease, policy)
    if now >= cap_at:
        return _refuse(RenewalRefusal.LIFETIME_CAP)
    if now >= lease.expires_at:
        return _refuse(RenewalRefusal.EXPIRED)
    if policy.max_renewals is not None and lease.renewals >= policy.max_renewals:
        return _refuse(RenewalRefusal.RENEWAL_LIMIT)
    new_expiry = max(lease.expires_at, min(now + policy.ttl, cap_at))
    renewed = replace(lease, expires_at=new_expiry, renewals=lease.renewals + 1)
    return RenewalDecision(allowed=True, lease=renewed, refusal=None)


def expiry_outcome(
    state: RequestState,
    lease: FencedLease | None,
    now: datetime,
    policy: RenewalPolicy,
) -> ExpiryOutcome:
    """What the sweep must do for a request at time now. An expired lease is one past its expiry or its lifetime cap.

    Claimed: an expired or missing lease requeues the request (Pending), the caller applies the attempt limit.
    CodeReady: an expired lease is closed and the request is NOT requeued. Its state and revisions are kept.
    Other states: an expired lease is closed; the state does not change.
    """
    if lease is None:
        return ExpiryOutcome.REQUEUE if state == RequestState.CLAIMED else ExpiryOutcome.KEEP
    effective_end = min(lease.expires_at, lifetime_end(lease, policy))
    if now < effective_end:
        return ExpiryOutcome.KEEP
    if state == RequestState.CLAIMED:
        return ExpiryOutcome.REQUEUE
    return ExpiryOutcome.CLOSE_LEASE
