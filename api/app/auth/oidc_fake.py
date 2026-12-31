"""Fake company identity provider for J02 (test-only, no network, no real IdP).

Verifies compact HS256 tokens signed with a test-only key. The issuer, audience and key are fixed test values
and are used only by tests and by the fake sign-in router behind `oidc_sign_in` (off by default, D-035).

Refusals:
- 401 (`TokenRefused`): malformed, unsigned or other algorithm, bad signature, wrong issuer, wrong audience, expired.
- 503 (`ProviderUnavailable`): the provider is down or not configured. Admin routes are refused, never anonymous.

Group mapping turns provider groups into one platform project role. When several groups map, the most privileged
role wins (ROLE_ORDER). A group with no mapping gives no role.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field

# Test-only identifiers. The signing key is not defined in application code: a test passes its own key to
# FakeIdentityProvider and issue_test_token, so no key ships with the platform.
TEST_ONLY_ISSUER = "https://fake-idp.test.invalid"
TEST_ONLY_AUDIENCE = "sbe-platform-test"

# Project roles from app/auth/rbac.py, most privileged first.
ROLE_ORDER: tuple[str, ...] = ("admin", "approver", "requester", "auditor", "viewer")


class ProviderUnavailable(Exception):
    """The identity provider cannot be reached or is not configured. Callers answer 503."""


class TokenRefused(Exception):
    """The token is not accepted. Callers answer 401 and must not say which check failed."""


@dataclass(frozen=True)
class VerifiedClaims:
    subject: str
    groups: tuple[str, ...]
    expires_at: int


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def issue_test_token(
    *,
    subject: str,
    expires_at: int,
    key: bytes,
    groups: tuple[str, ...] = (),
    audience: str = TEST_ONLY_AUDIENCE,
    issuer: str = TEST_ONLY_ISSUER,
) -> str:
    """Sign a test token. Tests use `key`, `audience` and `issuer` to build refused tokens on purpose."""
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {"sub": subject, "iss": issuer, "aud": audience, "exp": expires_at, "groups": list(groups)}
    signing_input = ".".join(
        _b64url_encode(json.dumps(part, separators=(",", ":"), sort_keys=True).encode("utf-8"))
        for part in (header, payload)
    )
    signature = hmac.new(key, signing_input.encode("ascii"), hashlib.sha256).digest()
    return f"{signing_input}.{_b64url_encode(signature)}"


def map_groups_to_role(groups: Iterable[str], mapping: Mapping[str, str]) -> str | None:
    """The most privileged role among the mapped groups, or None when no group is mapped."""
    mapped = {mapping[group] for group in groups if group in mapping}
    for role in ROLE_ORDER:
        if role in mapped:
            return role
    return None


@dataclass
class FakeIdentityProvider:
    key: bytes  # required: the signing key belongs to the test that builds the provider
    group_roles: Mapping[str, str] = field(default_factory=dict)
    issuer: str = TEST_ONLY_ISSUER
    audience: str = TEST_ONLY_AUDIENCE
    available: bool = True
    clock: Callable[[], float] = time.time

    def __post_init__(self) -> None:
        if not self.key:
            raise ValueError("a signing key is required")
        unknown = sorted({role for role in self.group_roles.values() if role not in ROLE_ORDER})
        if unknown:
            raise ValueError(f"group mapping names unknown roles: {', '.join(unknown)}")

    def verify(self, token: str) -> VerifiedClaims:
        if not self.available:
            raise ProviderUnavailable("identity provider unavailable")
        parts = token.split(".")
        if len(parts) != 3:
            raise TokenRefused("malformed")
        try:
            header = json.loads(_b64url_decode(parts[0]))
            payload = json.loads(_b64url_decode(parts[1]))
            signature = _b64url_decode(parts[2])
        except (ValueError, binascii.Error, UnicodeDecodeError) as exc:
            raise TokenRefused("malformed") from exc
        if not isinstance(header, dict) or header.get("alg") != "HS256":
            raise TokenRefused("algorithm")
        expected = hmac.new(self.key, f"{parts[0]}.{parts[1]}".encode("ascii"), hashlib.sha256).digest()
        if not hmac.compare_digest(expected, signature):
            raise TokenRefused("signature")
        if not isinstance(payload, dict):
            raise TokenRefused("malformed")
        if payload.get("iss") != self.issuer:
            raise TokenRefused("issuer")
        if payload.get("aud") != self.audience:
            raise TokenRefused("audience")
        expires_at = payload.get("exp")
        if not isinstance(expires_at, int) or isinstance(expires_at, bool) or expires_at <= self.clock():
            raise TokenRefused("expired")
        subject = payload.get("sub")
        groups = payload.get("groups", [])
        if not isinstance(subject, str) or not subject:
            raise TokenRefused("malformed")
        if not isinstance(groups, list) or not all(isinstance(group, str) for group in groups):
            raise TokenRefused("malformed")
        return VerifiedClaims(subject=subject, groups=tuple(groups), expires_at=expires_at)

    def role_for(self, groups: Iterable[str]) -> str | None:
        return map_groups_to_role(groups, self.group_roles)
