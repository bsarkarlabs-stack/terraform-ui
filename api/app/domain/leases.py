"""Lease rules for claimed requests (T-2.2). Pure functions; the clock is passed in, so tests control time.

A lease is a claim on one request by one agent. Only the token returned at claim time can renew or submit.
The database (later) stores only the token's digest, never the token itself.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.domain.agent_source import AGENT_SOURCES, DEFAULT_SOURCE
from app.domain.request_state import CLAIMABLE, RequestState


class LeaseError(ValueError):
    """Raised when a lease rule refuses an action. The message is safe to show to the agent."""


@dataclass(frozen=True)
class Lease:
    request_id: str
    holder: str
    token_digest: str
    expires_at: datetime
    source: str = DEFAULT_SOURCE  # where the claiming session came from (agent_source.py); set once, at claim time
    # E.12: False when the claiming session is revoked or past its expiry. Such a lease is not active.
    session_live: bool = True


def new_token() -> str:
    return secrets.token_urlsafe(32)


def digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def is_active(lease: Lease, now: datetime) -> bool:
    return lease.session_live and now < lease.expires_at


def acquire(
    request_id: str,
    state: RequestState,
    current: Lease | None,
    holder: str,
    now: datetime,
    ttl: timedelta,
    source: str = DEFAULT_SOURCE,
) -> tuple[Lease, str]:
    """Take a lease. Returns the lease and the plain token (shown once, never stored)."""
    if state not in CLAIMABLE:
        raise LeaseError(f"Request is in state {state.value} and cannot be claimed.")
    if current is not None and is_active(current, now):
        raise LeaseError("Request is already claimed by another agent.")
    if source not in AGENT_SOURCES:
        raise ValueError("unknown agent source")
    token = new_token()
    lease = Lease(
        request_id=request_id,
        holder=holder,
        token_digest=digest(token),
        expires_at=now + ttl,
        source=source,
    )
    return lease, token


def require_active(current: Lease | None, token: str, now: datetime) -> Lease:
    """Check that the token belongs to a lease that has not expired. Returns the lease when valid."""
    if current is None:
        raise LeaseError("No active lease for this request.")
    if not is_active(current, now):
        raise LeaseError("Lease has expired. Claim the request again.")
    if not hmac.compare_digest(current.token_digest, digest(token)):
        raise LeaseError("Lease token does not match this request.")
    return current


def renew(current: Lease | None, token: str, now: datetime, ttl: timedelta) -> Lease:
    lease = require_active(current, token, now)
    return Lease(
        request_id=lease.request_id,
        holder=lease.holder,
        token_digest=lease.token_digest,
        expires_at=now + ttl,
        source=lease.source,
        session_live=lease.session_live,
    )


def is_expired_claim(state: RequestState, current: Lease | None, now: datetime) -> bool:
    """True when a claimed request has lost its lease, so it must return to Pending (T2-02)."""
    return state == RequestState.CLAIMED and (current is None or not is_active(current, now))
