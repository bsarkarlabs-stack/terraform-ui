"""Stage J.5 (agent identity backed by company SSO): T-J5-01 and T-J5-02.

Source: docs/design/stage-j-plan.md (section 3, rows T-J5-01 and T-J5-02) and .claude/tasks/leads/lead-stage-j.md.
Stage E already has expiring, revocable project-scoped sessions (app/services/agent_session_auth.py). What J.5 adds is
the company identity behind a session, and removing the shared MCP token. Both are missing, so both tests are strict
xfail. The company-identity keyword below is the proposed interface; it does not exist yet.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.services.agent_session_auth import AgentSessionAuth, AgentSessionDenied, DenyReason, InMemorySessionStore
from app.services.mcp_arg_guard import refuse_session_credential_in_args

XFAIL_REASON = "J.5 not implemented; no phase file"

PROJECT = "project-alpha"
TTL = timedelta(minutes=30)
T0 = datetime(2026, 12, 29, 10, 0, tzinfo=UTC)
COMPANY_SUBJECT = "company:agent-owner@example.invalid"
SHARED_MCP_TOKEN = "SENTINEL-SHARED-MCP-TOKEN-5e1d"  # noqa: S105 - sentinel value, not a credential


class _Clock:
    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


@pytest.mark.xfail(strict=True, reason=XFAIL_REASON)
def test_t_j5_01_company_identity_session_expires_and_is_refused_after_revocation() -> None:
    # T-J5-01: an agent session from the company identity expires after its limit and is refused after revocation,
    # on the next call. Expiry and revocation already work for Stage E sessions; the company identity binding is new.
    clock = _Clock(T0)
    auth = AgentSessionAuth(InMemorySessionStore(), clock)

    issued = auth.issue(PROJECT, TTL, identity=COMPANY_SUBJECT)  # not supported yet
    assert issued.identity == COMPANY_SUBJECT

    auth.verify(issued.token, PROJECT)  # live session is accepted
    clock.now = T0 + TTL + timedelta(seconds=1)
    with pytest.raises(AgentSessionDenied) as expired:
        auth.verify(issued.token, PROJECT)
    assert expired.value.reason is DenyReason.EXPIRED

    fresh = auth.issue(PROJECT, TTL, identity=COMPANY_SUBJECT)
    assert auth.revoke(fresh.session_id) is True
    with pytest.raises(AgentSessionDenied) as revoked:
        auth.verify(fresh.token, PROJECT)
    assert revoked.value.reason is DenyReason.REVOKED


@pytest.mark.xfail(strict=True, reason=XFAIL_REASON)
def test_t_j5_02_shared_mcp_token_never_appears_in_a_tool_argument() -> None:
    # T-J5-02: no shared token appears in any tool argument or model-visible content. The guard refuses agent
    # session credentials today; the shared MCP token must be refused too once J.5 removes it.
    args = {"note": f"Authorization: Bearer {SHARED_MCP_TOKEN}"}

    with pytest.raises(ValueError) as refusal:
        refuse_session_credential_in_args(args)
    assert SHARED_MCP_TOKEN not in str(refusal.value)  # the refusal never echoes the token
