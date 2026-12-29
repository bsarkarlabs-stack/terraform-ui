"""Stage E.20 execution status of an agent (phase 02e). Pure label rules, no database.

The only server-side status rule is `_status_label` in app/routers/platform_api.py. It maps a session status and a
heartbeat freshness to the label shown on the Integrations page. The E.20 values `connected`, `busy` and
`background_not_configured` are not produced there yet, so those tests are strict xfail. The web layer maps some of
them in web/lib/agent-execution-status.ts, which is not part of this pytest suite.

- T-E20-01: a fresh active session is `connected`. (xfail: the API says `active`.)
- T-E20-02: an active lease makes the agent `busy`. (xfail: the label rule takes no lease input.)
- T-E20-03: a stale heartbeat or a lost session is `disconnected`. (passes)
- T-E20-04: a background-mode session shows `background_not_configured`. (xfail: the label rule takes no mode input.)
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


@pytest.mark.xfail(strict=True, reason="E.20 not implemented")
def test_t_e20_01_fresh_active_session_is_connected() -> None:
    """E.20-1 `connected`: session active, heartbeat within the timeout, no lease."""
    assert _status_label("active", True) == "connected"


@pytest.mark.xfail(strict=True, reason="E.20 not implemented")
def test_t_e20_02_active_lease_makes_the_agent_busy() -> None:
    """E.20-1 `busy`: an active lease. The label rule takes no lease input, so the call itself is refused."""
    assert _status_label("active", True, lease_active=True) == "busy"


@pytest.mark.xfail(strict=True, reason="E.20 not implemented")
def test_t_e20_04_background_mode_shows_background_not_configured() -> None:
    """E.20-1 `background_not_configured`. The label rule takes no execution-mode input, so the call is refused."""
    assert _status_label("active", True, execution_mode="background_agent") == "background_not_configured"
