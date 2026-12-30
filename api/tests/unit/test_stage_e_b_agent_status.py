"""Stage E.20 execution status of an agent (phase 02e). Pure label rules, no database.

The only server-side status rule is `_status_label` in app/routers/platform_api.py. GET /agents feeds it the session
row and the session's active lease; that path is tested in tests/db/test_agent_work_status.py.

- T-E20-01: a fresh active session is `connected`.
- T-E20-02: an active lease makes the agent `busy`.
- T-E20-03: a stale heartbeat or a lost session is `disconnected`.
- T-E20-04: a background-mode session shows `background_not_configured`.
- Precedence: background_not_configured, ended, disconnected, busy, connected.
"""

from __future__ import annotations

import pytest

from app.routers.platform_api import _status_label


def test_t_e20_03_stale_heartbeat_or_lost_session_is_disconnected() -> None:
    """An active session with a heartbeat older than the timeout, and a lost session, both show disconnected.
    A closed session is ended, so the two states stay apart on the page."""
    assert _status_label("active", False) == "disconnected"
    assert _status_label("lost", True) == "disconnected"
    assert _status_label("lost", False) == "disconnected"
    assert _status_label("closed", False) == "ended"


def test_t_e20_01_fresh_active_session_is_connected() -> None:
    """E.20-1 `connected`: session active, heartbeat within the timeout, no lease."""
    assert _status_label("active", True) == "connected"


def test_t_e20_02_active_lease_makes_the_agent_busy() -> None:
    """E.20-1 `busy`: an active lease."""
    assert _status_label("active", True, lease_active=True) == "busy"


def test_t_e20_04_background_mode_shows_background_not_configured() -> None:
    """E.20-1 `background_not_configured`: the reserved background mode."""
    assert _status_label("active", True, execution_mode="background_agent") == "background_not_configured"


@pytest.mark.parametrize(
    ("session_status", "fresh", "expected"),
    [
        ("active", False, "disconnected"),
        ("lost", True, "disconnected"),
        ("lost", False, "disconnected"),
        ("closed", True, "ended"),
        ("closed", False, "ended"),
    ],
)
def test_an_active_lease_never_makes_a_dead_session_busy(session_status: str, fresh: bool, expected: str) -> None:
    """Session and lease are renewed together (17.5), so a lease left by a silent agent only waits to expire."""
    assert _status_label(session_status, fresh, lease_active=True) == expected


@pytest.mark.parametrize("session_status", ["active", "lost", "closed"])
@pytest.mark.parametrize("fresh", [True, False])
@pytest.mark.parametrize("lease_active", [True, False])
def test_background_mode_wins_over_every_other_state(session_status: str, fresh: bool, lease_active: bool) -> None:
    label = _status_label(session_status, fresh, lease_active=lease_active, execution_mode="background_agent")
    assert label == "background_not_configured"
