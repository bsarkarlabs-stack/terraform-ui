"""Stage J.7 (new client onboarding and cross-client isolation): T-J7-01 and T-J7-02.

Source: docs/design/stage-j-plan.md (section 3, rows T-J7-01 and T-J7-02) and .claude/tasks/leads/lead-stage-j.md.
No client model, client registry or onboarding run exists. Both tests are strict xfail until J.7 is built.
Simulated: two stub clients and no real GitHub, AWS or state backend.
"""

from __future__ import annotations

import pytest

XFAIL_REASON = "J.7 not implemented; no phase file"


@pytest.mark.xfail(strict=True, reason=XFAIL_REASON)
def test_t_j7_01_two_clients_share_no_state_key_role_credential_or_audit_namespace() -> None:
    # T-J7-01: two clients share no state key, role, credential or audit namespace; a request from client A cannot
    # read client B.
    from app.services.clients import ClientRegistry  # not built yet

    registry = ClientRegistry()
    client_a = registry.create(name="client-alpha")
    client_b = registry.create(name="client-beta")

    assert client_a.state_key != client_b.state_key
    assert client_a.role_arn != client_b.role_arn
    assert client_a.credential_ref != client_b.credential_ref
    assert client_a.audit_namespace != client_b.audit_namespace
    # A request made as client A must not read client B's data.
    assert registry.read_as(client_a.client_id, client_b.client_id) is None


@pytest.mark.xfail(strict=True, reason=XFAIL_REASON)
def test_t_j7_02_onboarding_creates_separate_references_and_refuses_a_duplicate_name() -> None:
    # T-J7-02: a client onboarding run creates its separate repository, state and role references and refuses a
    # duplicate client name. Real GitHub and AWS calls are not made here: the onboarding service must run against
    # stub back ends in the unit tree.
    from app.services.client_onboarding import onboard_client  # not built yet

    first = onboard_client(name="client-gamma")
    assert first.repository_ref and first.state_ref and first.role_ref
    assert first.repository_ref != first.state_ref

    with pytest.raises(ValueError):
        onboard_client(name="client-gamma")
