"""Unit tests for AWS account identity verification (architect-review H2). Fake STS-shaped clients only: no AWS,
no network, no database, no real account IDs. The placeholder 123456789012 is the only account ID used, and
000000000000 stands for a wrong account."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

import pytest

from app.integrations.account_identity import (
    ALLOWED_STS_OPERATIONS,
    REASON_MESSAGES,
    AccountIdentity,
    AccountIdentityError,
    AccountVerification,
    IdentityReason,
    IdentityStatus,
    ReadOnlyViolationError,
    StsAccountIdentityAdapter,
    assert_allowed_operation,
    verify_account,
)

PLACEHOLDER_ACCOUNT = "123456789012"
WRONG_ACCOUNT = "000000000000"
ACCOUNT_REF = "uat-primary"
ROLE_REF = "sbe-discovery-read"
EXPECTED = {ACCOUNT_REF: PLACEHOLDER_ACCOUNT}
ACCOUNT_ID_SHAPE = re.compile(r"\d{12}")


class FakeStsClient:
    """Records every call. Only get_caller_identity is expected; any other method is recorded as a violation."""

    def __init__(self, response: Mapping[str, Any] | None = None, error: Exception | None = None) -> None:
        self._response: Mapping[str, Any] = response if response is not None else {"Account": PLACEHOLDER_ACCOUNT}
        self._error = error
        self.calls: list[str] = []

    def get_caller_identity(self) -> Mapping[str, Any]:
        self.calls.append("GetCallerIdentity")
        if self._error is not None:
            raise self._error
        return self._response

    def assume_role(self, **_: object) -> None:
        self.calls.append("AssumeRole")
        raise AssertionError("the identity check must never call AssumeRole")


class FakeFactory:
    """Stands in for the injected client factory. Records which role references were requested."""

    def __init__(self, client: FakeStsClient | None = None, error: Exception | None = None) -> None:
        self.client = client if client is not None else FakeStsClient()
        self._error = error
        self.roles: list[str] = []

    def __call__(self, role_ref: str) -> FakeStsClient:
        self.roles.append(role_ref)
        if self._error is not None:
            raise self._error
        return self.client


def _verify(
    factory: FakeFactory,
    *,
    read_role_ref: str | None = ROLE_REF,
    expected: Mapping[str, str] = EXPECTED,
) -> AccountVerification:
    return verify_account(
        StsAccountIdentityAdapter(factory),
        account_ref=ACCOUNT_REF,
        read_role_ref=read_role_ref,
        expected_accounts=expected,
    )


def test_matching_account_is_verified() -> None:
    factory = FakeFactory()
    result = _verify(factory)

    assert result.status is IdentityStatus.VERIFIED
    assert result.reason is IdentityReason.MATCHED
    assert result.account_ref == ACCOUNT_REF
    assert factory.roles == [ROLE_REF]
    assert factory.client.calls == ["GetCallerIdentity"]


def test_wrong_account_is_an_explicit_mismatch_and_leaks_no_account_id() -> None:
    factory = FakeFactory(FakeStsClient({"Account": WRONG_ACCOUNT}))
    result = _verify(factory)

    assert result.status is IdentityStatus.MISMATCH
    assert result.reason is IdentityReason.ACCOUNT_MISMATCH
    rendered = f"{result!r} {result.message}"
    assert PLACEHOLDER_ACCOUNT not in rendered
    assert WRONG_ACCOUNT not in rendered


def test_client_error_gives_unverified_and_drops_error_text() -> None:
    secret_text = f"AccessDenied for principal {PLACEHOLDER_ACCOUNT}"
    factory = FakeFactory(FakeStsClient(error=RuntimeError(secret_text)))
    result = _verify(factory)

    assert result.status is IdentityStatus.UNVERIFIED
    assert result.reason is IdentityReason.IDENTITY_UNAVAILABLE
    rendered = f"{result!r} {result.message}"
    assert PLACEHOLDER_ACCOUNT not in rendered
    assert "AccessDenied" not in rendered


def test_factory_failure_gives_unverified() -> None:
    factory = FakeFactory(error=ConnectionError("no route"))
    result = _verify(factory)

    assert result.status is IdentityStatus.UNVERIFIED
    assert result.reason is IdentityReason.IDENTITY_UNAVAILABLE


@pytest.mark.parametrize("response", [{}, {"Account": None}, {"Account": "12345"}, {"Account": 123456789012}])
def test_malformed_identity_response_is_unverified(response: Mapping[str, Any]) -> None:
    result = _verify(FakeFactory(FakeStsClient(response)))

    assert result.status is IdentityStatus.UNVERIFIED
    assert result.reason is IdentityReason.IDENTITY_MALFORMED


def test_missing_read_role_is_unverified_without_any_aws_call() -> None:
    factory = FakeFactory()
    result = _verify(factory, read_role_ref=None)

    assert result.reason is IdentityReason.ROLE_NOT_CONFIGURED
    assert result.status is IdentityStatus.UNVERIFIED
    assert factory.roles == []


def test_account_shaped_role_ref_is_refused_and_never_reaches_aws() -> None:
    factory = FakeFactory()
    account_shaped_ref = f"{PLACEHOLDER_ACCOUNT}:sbe-discovery-read"
    result = _verify(factory, read_role_ref=account_shaped_ref)

    assert result.reason is IdentityReason.ROLE_REFERENCE_INVALID
    assert result.status is IdentityStatus.UNVERIFIED
    assert factory.roles == []
    assert PLACEHOLDER_ACCOUNT not in f"{result!r} {result.message}"


def test_missing_expectation_is_unverified_without_any_aws_call() -> None:
    factory = FakeFactory()
    result = _verify(factory, expected={})

    assert result.reason is IdentityReason.EXPECTATION_MISSING
    assert result.status is IdentityStatus.UNVERIFIED
    assert factory.roles == []


@pytest.mark.parametrize("bad_expectation", ["prod-account", "12345", "1234567890123"])
def test_malformed_expectation_is_unverified_without_any_aws_call(bad_expectation: str) -> None:
    factory = FakeFactory()
    result = _verify(factory, expected={ACCOUNT_REF: bad_expectation})

    assert result.reason is IdentityReason.EXPECTATION_INVALID
    assert result.status is IdentityStatus.UNVERIFIED
    assert factory.roles == []


def test_any_exception_from_a_custom_adapter_fails_closed() -> None:
    class BrokenAdapter:
        def verified_identity(self, role_ref: str) -> AccountIdentity:
            raise KeyError(PLACEHOLDER_ACCOUNT)

    result = verify_account(
        BrokenAdapter(),
        account_ref=ACCOUNT_REF,
        read_role_ref=ROLE_REF,
        expected_accounts=EXPECTED,
    )

    assert result.status is IdentityStatus.UNVERIFIED
    assert result.reason is IdentityReason.IDENTITY_UNAVAILABLE
    assert PLACEHOLDER_ACCOUNT not in f"{result!r} {result.message}"


def test_only_get_caller_identity_is_allowed() -> None:
    assert frozenset({"GetCallerIdentity"}) == ALLOWED_STS_OPERATIONS
    assert_allowed_operation("GetCallerIdentity")
    for operation in ("AssumeRole", "GetSessionToken", "GetFederationToken", "AssumeRoleWithWebIdentity"):
        with pytest.raises(ReadOnlyViolationError):
            assert_allowed_operation(operation)


def test_successful_check_calls_no_operation_other_than_get_caller_identity() -> None:
    factory = FakeFactory()
    _verify(factory)

    assert factory.client.calls == ["GetCallerIdentity"]
    assert "AssumeRole" not in factory.client.calls


def test_adapter_raises_with_reason_only_and_hides_account_id_from_identity_repr() -> None:
    adapter = StsAccountIdentityAdapter(FakeFactory())
    identity = adapter.verified_identity(ROLE_REF)

    assert identity.account_id == PLACEHOLDER_ACCOUNT
    assert PLACEHOLDER_ACCOUNT not in repr(identity)

    with pytest.raises(AccountIdentityError) as excinfo:
        StsAccountIdentityAdapter(FakeFactory(error=RuntimeError(PLACEHOLDER_ACCOUNT))).verified_identity(ROLE_REF)
    assert excinfo.value.reason is IdentityReason.IDENTITY_UNAVAILABLE
    assert PLACEHOLDER_ACCOUNT not in str(excinfo.value)


def test_every_reason_has_a_fixed_message_without_an_account_id() -> None:
    assert set(REASON_MESSAGES) == set(IdentityReason)
    for reason, message in REASON_MESSAGES.items():
        assert message, reason
        assert ACCOUNT_ID_SHAPE.search(message) is None, reason
        assert "arn:" not in message, reason
