"""Stage E04: heartbeat health of an agent session (manual Cursor session or simulated agent).

Pure rules with no database access, so every caller gives the same answer for the same row:
- A heartbeat is proof that the agent is alive. It moves last_heartbeat_at forward and never moves a lease expiry
  (master 17.5; request_queue.heartbeat calls touch_session only).
- An active session is `connected` while its last heartbeat is no older than the timeout. An active session that has
  gone silent is `stale` until the recovery pass (request_queue.sweep_all) marks it `lost`.
- `lost` and `closed` are terminal here. A heartbeat never revives them; the store refuses it (touch_session).
- The timeout is SBE_HEARTBEAT_TIMEOUT_SECONDS, checked against the same range as app/config.py.

Freshness uses the same cutoff as the status page (platform_api._session_page) and the sweep (mark_lost_sessions):
a session is fresh when last_heartbeat_at >= now - timeout.
"""

from __future__ import annotations

from datetime import datetime, timedelta

CONNECTED = "connected"
STALE = "stale"
LOST = "lost"
CLOSED = "closed"
HEARTBEAT_STATES = frozenset({CONNECTED, STALE, LOST, CLOSED})

SESSION_STATUSES = frozenset({"active", "lost", "closed"})
MIN_TIMEOUT = timedelta(seconds=10)
MAX_TIMEOUT = timedelta(seconds=3600)


def validate_timeout(timeout: timedelta) -> timedelta:
    """The heartbeat timeout, or ValueError when it is outside the configured range (10 to 3600 seconds)."""
    if not MIN_TIMEOUT <= timeout <= MAX_TIMEOUT:
        raise ValueError("heartbeat timeout must be between 10 and 3600 seconds.")
    return timeout


def _aware(value: datetime, name: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware.")
    return value


def sweep_cutoff(now: datetime, timeout: timedelta) -> datetime:
    """Sessions with last_heartbeat_at before this instant are silent. The recovery pass passes the same value."""
    return _aware(now, "now") - validate_timeout(timeout)


def heartbeat_deadline(last_heartbeat_at: datetime, timeout: timedelta) -> datetime:
    """The instant after which an active session counts as silent, given its last heartbeat."""
    return _aware(last_heartbeat_at, "last_heartbeat_at") + validate_timeout(timeout)


def heartbeat_state(session_status: str, last_heartbeat_at: datetime, now: datetime, timeout: timedelta) -> str:
    """connected, stale, lost or closed for one session row. Raises ValueError for an unknown stored status.

    A stored `lost` or `closed` status wins over the clock. A future heartbeat (clock skew) counts as fresh; the
    sweep never moves a session backwards, so the next heartbeat simply moves last_heartbeat_at again.
    """
    if session_status not in SESSION_STATUSES:
        raise ValueError(f"unknown session status: {session_status}")
    if session_status == "closed":
        return CLOSED
    if session_status == "lost":
        return LOST
    silence = _aware(now, "now") - _aware(last_heartbeat_at, "last_heartbeat_at")
    return CONNECTED if silence <= validate_timeout(timeout) else STALE


def heartbeat_is_fresh(last_heartbeat_at: datetime, now: datetime, timeout: timedelta) -> bool:
    """True when last_heartbeat_at is inside the timeout. Same rule as heartbeat_state(active)."""
    return _aware(last_heartbeat_at, "last_heartbeat_at") >= sweep_cutoff(now, timeout)
