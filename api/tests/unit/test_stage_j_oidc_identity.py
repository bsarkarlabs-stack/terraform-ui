"""Stage J.1 (company SSO for admin roles, SEC-J1): T-J1-01 to T-J1-04.

Source: docs/design/stage-j-plan.md (section 3, rows T-J1-01 to T-J1-04) and .claude/tasks/leads/lead-stage-j.md.
No Stage J phase file exists. Every test is a strict xfail until J.1 is built: auth_mode "oidc" answers 503 today
(app/auth/identity.py), and there is no OIDC verifier, group mapping or identity module yet.
No network, no database, no real identity provider.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.auth.identity import current_identity

XFAIL_REASON = "J.1 not implemented; no phase file"

# Stub bearer values. They are not JWTs and nothing decodes them: the point is that a token the IdP would refuse
# must be answered with 401, not with the 503 "not configured" refusal that oidc mode gives today.
STUB_WRONG_AUDIENCE = "stub-token:aud=another-application:exp=2099-01-01T00:00:00Z"
STUB_EXPIRED = "stub-token:aud=sbe-platform:exp=2000-01-01T00:00:00Z"


def _request(auth_mode: str, token: str | None = None) -> SimpleNamespace:
    headers = {"authorization": f"Bearer {token}"} if token is not None else {}
    settings = SimpleNamespace(auth_mode=auth_mode, dev_user_login="dev")
    app = SimpleNamespace(state=SimpleNamespace(app_settings=settings, engine=None))
    return SimpleNamespace(headers=headers, app=app)


@pytest.mark.xfail(strict=True, reason=XFAIL_REASON)
@pytest.mark.parametrize("token", [STUB_WRONG_AUDIENCE, STUB_EXPIRED], ids=["wrong-audience", "expired"])
def test_t_j1_01_wrong_audience_or_expired_token_is_refused_with_401(token: str) -> None:
    # T-J1-01: a token from a stub issuer with the wrong audience or an expired time is refused with 401.
    with pytest.raises(HTTPException) as refusal:
        current_identity(_request("oidc", token))  # type: ignore[arg-type]
    assert refusal.value.status_code == 401


@pytest.mark.xfail(strict=True, reason=XFAIL_REASON)
def test_t_j1_02_unreachable_identity_provider_refuses_every_admin_route() -> None:
    # T-J1-02: when the IdP cannot be reached, the refusal is fail-closed. The check goes through the IdP client,
    # which does not exist yet, so this fails on import until J.1 is built.
    from app.auth.oidc import OidcVerifier  # not built yet

    verifier = OidcVerifier(issuer="https://idp.invalid.example", audience="sbe-platform", timeout_seconds=1)
    with pytest.raises(HTTPException) as refusal:
        verifier.verify(STUB_EXPIRED)
    assert refusal.value.status_code in {401, 403, 503}
    # No anonymous identity outside APP_ENV=local: the verifier never returns an identity for an unreachable IdP.
    assert verifier.anonymous_allowed is False


@pytest.mark.xfail(strict=True, reason=XFAIL_REASON)
def test_t_j1_03_mapped_group_gives_admin_and_unmapped_group_gets_no_role() -> None:
    # T-J1-03: a group mapped to admin gives admin on the project; an unmapped group gets no role.
    # Simulated here with a stub group list. The real IdP check is a later, owner-run step.
    from app.auth.oidc import map_groups_to_role  # not built yet

    mapping = {"sbe-project-admins": "admin"}
    assert map_groups_to_role(["sbe-project-admins"], mapping) == "admin"
    assert map_groups_to_role(["some-unmapped-group"], mapping) is None


@pytest.mark.xfail(strict=True, reason=XFAIL_REASON)
def test_t_j1_04_project_isolation_is_unchanged_for_oidc_users() -> None:
    # T-J1-04: a user from project A gets 404 on project B, the same as today (app/auth/rbac.py), now through the
    # OIDC identity path. The OIDC path does not exist yet, so this fails on import.
    from app.auth.oidc import resolve_oidc_identity  # not built yet

    with pytest.raises(HTTPException) as refusal:
        resolve_oidc_identity(token=STUB_EXPIRED, project_slug="project-b")  # member of project A only
    assert refusal.value.status_code == 404
