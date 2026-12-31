"""Stage J02 (ungated part): fake company sign-in, group mapping, and no database credential in audit output.

Host-runnable: no database, no Docker, no network, no real identity provider. The router is mounted on a small test-only
FastAPI app, so app.main (which imports the regex-based inventory chain) is not needed.

Not covered here (GATED on H01-H03 and K05): second-client references and state keys, offboarding on the next request,
managed database rules. See docs/LAPTOP_2_DEVELOPMENT_PLAN.md J02.

Every credential-shaped value below is built at runtime from parts, so no secret-shaped literal sits in the source.
"""

from __future__ import annotations

import base64
import json
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.auth.oidc_fake import (
    ROLE_ORDER,
    TEST_ONLY_AUDIENCE,
    TEST_ONLY_ISSUER,
    FakeIdentityProvider,
    ProviderUnavailable,
    TokenRefused,
    issue_test_token,
    map_groups_to_role,
)
from app.domain.secret_check import secret_rules_in
from app.routers import identity_fake_api
from app.security.redaction import looks_like_secret
from app.services import audit

NOW = 1_800_000_000
EXPIRES = NOW + 300
GROUP_ROLES = {
    "sbe-platform-admins": "admin",
    "sbe-project-requesters": "requester",
    "sbe-project-auditors": "auditor",
}
FLAG = frozenset({"oidc_sign_in"})
# Test-only signing key. It lives in this test file only, never in application code.
TEST_KEY = b"j02-test-only-signing-key-never-used-outside-tests"

# Test-only literals built from parts. Not credentials.
DB_PASSWORD = "Zx9" + "qLm2" + "RtV"
DB_DSN = "postgresql://sbe_app:" + DB_PASSWORD + "@db.internal:5432/sbe"
LABELLED_PASSWORD = "password = " + "hunter" + "22abc"


def _provider(**overrides: Any) -> FakeIdentityProvider:
    options: dict[str, Any] = {"key": TEST_KEY, "group_roles": GROUP_ROLES, "clock": lambda: NOW}
    options.update(overrides)
    return FakeIdentityProvider(**options)


def _client(*, flags: frozenset[str] = FLAG, provider: FakeIdentityProvider | None = None) -> TestClient:
    app = FastAPI()
    app.state.app_settings = SimpleNamespace(features=flags)
    app.state.engine = None
    if provider is not None:
        app.state.fake_identity_provider = provider
    app.include_router(identity_fake_api.router)
    return TestClient(app, raise_server_exceptions=False)


def _bearer(token: str) -> dict[str, str]:
    return {"authorization": f"Bearer {token}"}


def _token(**overrides: Any) -> str:
    options: dict[str, Any] = {"subject": "user-one", "expires_at": EXPIRES, "key": TEST_KEY}
    options.update(overrides)
    return issue_test_token(**options)


def _b64(obj: dict[str, Any]) -> str:
    return base64.urlsafe_b64encode(json.dumps(obj).encode()).rstrip(b"=").decode()


# Clause 1: fake identity provider.


def test_valid_admin_token_passes_the_admin_probe() -> None:
    client = _client(provider=_provider())
    token = _token(groups=("sbe-platform-admins",))
    response = client.get("/api/v1/identity-fake/admin-probe", headers=_bearer(token))
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_wrong_audience_is_refused_with_401() -> None:
    client = _client(provider=_provider())
    token = _token(groups=("sbe-platform-admins",), audience="another-application")
    response = client.get("/api/v1/identity-fake/whoami", headers=_bearer(token))
    assert response.status_code == 401
    with pytest.raises(TokenRefused):
        _provider().verify(token)


def test_expired_token_is_refused_with_401() -> None:
    client = _client(provider=_provider())
    token = _token(groups=("sbe-platform-admins",), expires_at=NOW - 1)
    response = client.get("/api/v1/identity-fake/admin-probe", headers=_bearer(token))
    assert response.status_code == 401


def test_token_signed_with_another_key_is_refused_with_401() -> None:
    client = _client(provider=_provider())
    token = _token(groups=("sbe-platform-admins",), key=b"a-different-test-key")
    response = client.get("/api/v1/identity-fake/admin-probe", headers=_bearer(token))
    assert response.status_code == 401


def test_wrong_issuer_is_refused_with_401() -> None:
    client = _client(provider=_provider())
    token = _token(issuer="https://other-idp.test.invalid")
    response = client.get("/api/v1/identity-fake/whoami", headers=_bearer(token))
    assert response.status_code == 401


def test_unsigned_or_other_algorithm_token_is_refused_with_401() -> None:
    client = _client(provider=_provider())
    payload = {"sub": "user-one", "iss": TEST_ONLY_ISSUER, "aud": TEST_ONLY_AUDIENCE, "exp": EXPIRES}
    unsigned = f"{_b64({'alg': 'none', 'typ': 'JWT'})}.{_b64(payload)}."
    response = client.get("/api/v1/identity-fake/whoami", headers=_bearer(unsigned))
    assert response.status_code == 401


@pytest.mark.parametrize(
    "header",
    [{}, {"authorization": "Basic abc"}, {"authorization": "Bearer "}, {"authorization": "garbage"}],
    ids=["missing", "wrong-scheme", "empty-bearer", "no-scheme"],
)
def test_missing_or_malformed_credentials_are_refused_with_401(header: dict[str, str]) -> None:
    client = _client(provider=_provider())
    response = client.get("/api/v1/identity-fake/whoami", headers=header)
    assert response.status_code == 401


def test_refusal_bodies_do_not_echo_the_token() -> None:
    client = _client(provider=_provider())
    token = _token(groups=("sbe-platform-admins",), expires_at=NOW - 1)
    response = client.get("/api/v1/identity-fake/admin-probe", headers=_bearer(token))
    assert token not in response.text
    assert response.json()["detail"] == "authentication required"


def test_provider_down_refuses_admin_routes_with_503() -> None:
    client = _client(provider=_provider(available=False))
    token = _token(groups=("sbe-platform-admins",))
    response = client.get("/api/v1/identity-fake/admin-probe", headers=_bearer(token))
    assert response.status_code == 503
    assert response.json()["detail"] == "identity provider unavailable"


def test_provider_down_refuses_whoami_even_with_a_valid_token() -> None:
    client = _client(provider=_provider(available=False))
    response = client.get("/api/v1/identity-fake/whoami", headers=_bearer(_token()))
    assert response.status_code == 503


def test_no_provider_configured_fails_closed_with_503() -> None:
    client = _client(provider=None)
    response = client.get("/api/v1/identity-fake/admin-probe", headers=_bearer(_token(groups=("sbe-platform-admins",))))
    assert response.status_code == 503
    assert response.json()["detail"] == "identity provider not configured"


def test_provider_down_raises_provider_unavailable_from_verify() -> None:
    with pytest.raises(ProviderUnavailable):
        _provider(available=False).verify(_token())


# Clause 1: group-to-role mapping.


@pytest.mark.parametrize(
    ("groups", "expected"),
    [
        (["sbe-platform-admins"], "admin"),
        (["sbe-project-requesters"], "requester"),
        (["sbe-project-auditors"], "auditor"),
        (["some-unmapped-group"], None),
        ([], None),
        (["sbe-project-auditors", "sbe-platform-admins"], "admin"),
    ],
    ids=["admin", "requester", "auditor", "unmapped", "no-groups", "most-privileged-wins"],
)
def test_group_mapping_gives_the_most_privileged_mapped_role(groups: list[str], expected: str | None) -> None:
    assert map_groups_to_role(groups, GROUP_ROLES) == expected


def test_requester_token_is_forbidden_on_the_admin_probe() -> None:
    client = _client(provider=_provider())
    token = _token(groups=("sbe-project-requesters",))
    response = client.get("/api/v1/identity-fake/admin-probe", headers=_bearer(token))
    assert response.status_code == 403


def test_unmapped_group_signs_in_with_no_role_and_no_admin_access() -> None:
    client = _client(provider=_provider())
    token = _token(groups=("some-unmapped-group",))
    whoami = client.get("/api/v1/identity-fake/whoami", headers=_bearer(token))
    assert whoami.status_code == 200
    assert whoami.json() == {"subject": "user-one", "role": None}
    assert client.get("/api/v1/identity-fake/admin-probe", headers=_bearer(token)).status_code == 403


def test_mapping_with_an_unknown_role_is_rejected_at_construction() -> None:
    with pytest.raises(ValueError, match="unknown roles"):
        FakeIdentityProvider(key=TEST_KEY, group_roles={"sbe-x": "superuser"})


def test_every_mapped_role_is_a_known_platform_role() -> None:
    assert set(GROUP_ROLES.values()) <= set(ROLE_ORDER)


# Flag: the whole sign-in is off by default (D-035). Off answers 404.


@pytest.mark.parametrize("path", ["/api/v1/identity-fake/whoami", "/api/v1/identity-fake/admin-probe"])
def test_sign_in_is_404_when_the_flag_is_off(path: str) -> None:
    client = _client(flags=frozenset(), provider=_provider())
    response = client.get(path, headers=_bearer(_token(groups=("sbe-platform-admins",))))
    assert response.status_code == 404


# Clause 3: no database credential in audit output, and the shared scanner knows DSN shapes.


class _CapturingConnection:
    def __init__(self) -> None:
        self.statements: list[Any] = []

    def execute(self, statement: Any) -> None:
        self.statements.append(statement)


def _audit_param_values(**kwargs: Any) -> list[str]:
    conn = _CapturingConnection()
    audit.record(
        conn, project_id=None, actor_type="user", actor_id="user-one", action="connect", outcome="denied", **kwargs
    )  # type: ignore[arg-type]
    values: list[str] = []
    for statement in conn.statements:
        values.extend(str(value) for value in statement.compile().params.values() if value is not None)
    return values


def test_clean_detail_redacts_a_dsn_in_an_allowed_key() -> None:
    cleaned = audit.clean_detail({"reason": f"connect failed for {DB_DSN}"})
    assert cleaned == {"reason": "[redacted]"}


def test_clean_detail_redacts_a_password_assignment_in_an_allowed_key() -> None:
    assert audit.clean_detail({"reason": LABELLED_PASSWORD}) == {"reason": "[redacted]"}


def test_clean_detail_keeps_benign_detail_unchanged() -> None:
    detail = {"reason": "connection timed out", "count": 3, "role": "auditor", "code": "E42"}
    assert audit.clean_detail(detail) == detail


def test_record_writes_no_database_credential_in_any_column() -> None:
    values = _audit_param_values(
        target_type="connection",
        target_id=DB_DSN,
        detail={"reason": f"retry against {DB_DSN}", "code": LABELLED_PASSWORD},
    )
    assert values, "the audit insert must carry parameters"
    for value in values:
        assert DB_PASSWORD not in value
        assert "postgresql://" not in value
        assert "hunter" not in value


def test_record_scrubs_a_credential_placed_in_the_actor_or_action() -> None:
    conn = _CapturingConnection()
    audit.record(
        conn,  # type: ignore[arg-type]
        project_id=None,
        actor_type="user",
        actor_id=DB_DSN,
        action=LABELLED_PASSWORD,
        outcome="denied",
    )
    rendered = " ".join(str(value) for value in conn.statements[0].compile().params.values())
    assert DB_PASSWORD not in rendered


@pytest.mark.parametrize(
    "text",
    [
        DB_DSN,
        "postgres://u:" + DB_PASSWORD + "@h/db",
        "mysql+pymysql://root:" + DB_PASSWORD + "@h/x",
        "reason: connect failed for " + DB_DSN,
        # A generated password may contain "/": the whole run up to "@" is the password.
        "postgresql://user:pa/ss" + "@host/db",
        "postgresql://user:" + DB_PASSWORD + "/tail@host/db",
    ],
    ids=["postgresql", "postgres-short-user", "mysql-driver", "embedded", "slash-in-password", "slash-then-at"],
)
def test_scanner_flags_a_dsn_with_a_password(text: str) -> None:
    assert secret_rules_in(text) == ("connection-string-with-password",)


# Known false positive (backlog, PM decision): a path with ":" and a later "@" is read as userinfo. Pinned as flagged
# so the trade-off stays visible; a missed real secret is worse than one false positive.
def test_scanner_known_false_positive_path_colon_at_is_flagged() -> None:
    assert secret_rules_in("http://host:8080/path:x@y") == ("connection-string-with-password",)


@pytest.mark.parametrize(
    "text",
    [
        "postgresql://db.internal:5432/sbe",
        "https://example.com:8443/path",
        "git@github.com:org/repo.git",
        "https://user@example.com/resource",
        # An email or @ after a query or fragment is not userinfo.
        "https://host:443?user=bob@corp.com",
        "http://localhost:3000?email=a@b.c",
        "https://host:8443#team@eng",
        "https://example.com/a?next=x@y.z",
    ],
    ids=[
        "no-credentials-port",
        "https-port",
        "scp-git-address",
        "user-without-password",
        "query-email-443",
        "query-email-localhost",
        "fragment-at",
        "query-after-path",
    ],
)
def test_scanner_keeps_credential_free_addresses_valid(text: str) -> None:
    assert secret_rules_in(text) == ()


def test_401_responses_carry_a_bearer_challenge() -> None:
    client = _client(provider=_provider())
    refused = client.get("/api/v1/identity-fake/whoami", headers=_bearer(_token(expires_at=NOW - 1)))
    assert refused.status_code == 401
    assert refused.headers.get("www-authenticate") == "Bearer"
    missing = client.get("/api/v1/identity-fake/whoami")
    assert missing.status_code == 401
    assert missing.headers.get("www-authenticate") == "Bearer"


def test_provider_refuses_to_start_without_a_signing_key() -> None:
    with pytest.raises(ValueError, match="signing key"):
        FakeIdentityProvider(key=b"", clock=lambda: NOW)


def test_signing_key_is_not_defined_in_application_code() -> None:
    import app.auth.oidc_fake as oidc_fake

    assert not hasattr(oidc_fake, "TEST_ONLY_SIGNING_KEY")


K04_DIGEST = "3f" * 32  # a 64-hex digest shape, like a fingerprint or content hash


def test_a_64_hex_digest_is_not_treated_as_a_secret_by_the_audit_scrub() -> None:
    assert not looks_like_secret(K04_DIGEST)
    assert audit.clean_detail({"code": K04_DIGEST, "reason": f"digest {K04_DIGEST}"}) == {
        "code": K04_DIGEST,
        "reason": f"digest {K04_DIGEST}",
    }
    conn = _CapturingConnection()
    audit.record(
        conn,  # type: ignore[arg-type]
        project_id=None,
        actor_type="user",
        actor_id="user-one",
        action="onboarding.draft_save",
        outcome="allowed",
        target_type="onboarding_draft",
        target_id=K04_DIGEST,
    )
    assert K04_DIGEST in [str(value) for value in conn.statements[0].compile().params.values()]
