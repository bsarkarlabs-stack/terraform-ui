"""Simulated company sign-in for J02 (test-only provider, no network).

Every route needs the flag `oidc_sign_in` (off answers 404). The provider is read from
`app.state.fake_identity_provider`.
Without one the routes answer 503 (fail closed), never an anonymous identity. Refusal details are fixed strings and
never echo the token.
"""

from __future__ import annotations

import os

from fastapi import APIRouter, Depends, HTTPException, Request

from app.auth.oidc_fake import FakeIdentityProvider, ProviderUnavailable, TokenRefused, VerifiedClaims
from app.feature_flags import require_feature

router = APIRouter(
    prefix="/api/v1/identity-fake",
    tags=["identity"],
    dependencies=[Depends(require_feature("oidc_sign_in"))],
)


_CHALLENGE = {"WWW-Authenticate": "Bearer"}


# Test-only group names for the local fake provider. Real company groups are a later, owner-run step.
LOCAL_GROUP_ROLES: dict[str, str] = {
    "sbe-platform-admins": "admin",
    "sbe-project-requesters": "requester",
    "sbe-project-auditors": "auditor",
}
LOCAL_KEY_ENV = "SBE_FAKE_IDP_KEY"
_MIN_KEY_BYTES = 32


def _local_provider(request: Request) -> FakeIdentityProvider | None:
    """The fake provider for a local or test run. Its signing key comes from SBE_FAKE_IDP_KEY (at least 32 bytes),
    set by the developer in the local environment. Outside APP_ENV local or test there is none, so the route fails
    closed."""
    settings = request.app.state.app_settings
    if getattr(settings, "app_env", "production") not in {"local", "test"}:
        return None
    key = os.environ.get(LOCAL_KEY_ENV, "").encode("utf-8")
    if len(key) < _MIN_KEY_BYTES:
        return None
    provider = FakeIdentityProvider(key=key, group_roles=LOCAL_GROUP_ROLES)
    request.app.state.fake_identity_provider = provider
    return provider


def _provider(request: Request) -> FakeIdentityProvider:
    provider: FakeIdentityProvider | None = getattr(request.app.state, "fake_identity_provider", None)
    if provider is None:
        provider = _local_provider(request)
    if provider is None:
        raise HTTPException(status_code=503, detail="identity provider not configured")
    return provider


def _bearer_token(request: Request) -> str:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(status_code=401, detail="authentication required", headers=_CHALLENGE)
    return token.strip()


def _caller(request: Request) -> tuple[VerifiedClaims, str | None]:
    provider = _provider(request)
    token = _bearer_token(request)
    try:
        claims = provider.verify(token)
    except ProviderUnavailable as exc:
        raise HTTPException(status_code=503, detail="identity provider unavailable") from exc
    except TokenRefused as exc:
        raise HTTPException(status_code=401, detail="authentication required", headers=_CHALLENGE) from exc
    return claims, provider.role_for(claims.groups)


@router.get("/whoami", response_model=dict[str, str | None])
def whoami(request: Request) -> dict[str, str | None]:
    claims, role = _caller(request)
    return {"subject": claims.subject, "role": role}


@router.get("/admin-probe", response_model=dict[str, str])
def admin_probe(request: Request) -> dict[str, str]:
    _, role = _caller(request)
    if role != "admin":
        raise HTTPException(status_code=403, detail="not allowed for your role")
    return {"status": "ok"}
