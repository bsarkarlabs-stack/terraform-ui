"""AWS account identity verification (architect-review H2; owner direction 29 Dec 2026).

Before discovery or deployment, the account that a target's read role actually reaches must be the account the target
expects. This module provides that check as an interface with an injected STS-shaped client. It performs no database
access and no network access on its own: the production client factory (which would assume the read role) is wiring
for a later step and is not part of this module.

Rules enforced here:
- The only operation the identity check may call is STS GetCallerIdentity. Anything else is refused before the client
  is touched (deny-by-default allowlist).
- The expected account ID is supplied by the caller from the provider-side configuration (decision O-1). It is never
  read from, or written to, a database row, and it is never part of a returned result.
- Every failure path is an explicit, fail-closed result: `mismatch` or `unverified`. Nothing is silently accepted.
- Messages are fixed text per reason. No account ID, ARN, role ARN or exception text from the client is ever returned,
  logged or placed in a message.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Final, Protocol

# A role reference is a platform name for the read role (aws_accounts.read_role_ref), never an ARN.
_ROLE_REF_RE: Final = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")
_ACCOUNT_ID_RE: Final = re.compile(r"\d{12}")

# The only AWS operation this module may call. Deny-by-default: no prefix (Get, Describe, List) is enough on its own.
ALLOWED_STS_OPERATIONS: Final[frozenset[str]] = frozenset({"GetCallerIdentity"})


class IdentityStatus(StrEnum):
    VERIFIED = "verified"
    MISMATCH = "mismatch"
    UNVERIFIED = "unverified"


class IdentityReason(StrEnum):
    MATCHED = "matched"
    ACCOUNT_MISMATCH = "account_mismatch"
    ROLE_NOT_CONFIGURED = "role_not_configured"
    ROLE_REFERENCE_INVALID = "role_reference_invalid"
    EXPECTATION_MISSING = "expectation_missing"
    EXPECTATION_INVALID = "expectation_invalid"
    IDENTITY_UNAVAILABLE = "identity_unavailable"
    IDENTITY_MALFORMED = "identity_malformed"


# Fixed text only. None of these messages may contain an account ID, an ARN or client error text.
REASON_MESSAGES: Final[Mapping[IdentityReason, str]] = {
    IdentityReason.MATCHED: "The account reached by the read role matches the expected account for this reference.",
    IdentityReason.ACCOUNT_MISMATCH: (
        "The account reached by the read role does not match the expected account for this reference. "
        "Discovery and deployment must not run."
    ),
    IdentityReason.ROLE_NOT_CONFIGURED: (
        "No read role is configured for this account reference. The account is unverified."
    ),
    IdentityReason.ROLE_REFERENCE_INVALID: (
        "The read role reference is not a valid role name. The account is unverified."
    ),
    IdentityReason.EXPECTATION_MISSING: (
        "No expected account is configured for this reference. The account is unverified."
    ),
    IdentityReason.EXPECTATION_INVALID: ("The expected account configuration is not valid. The account is unverified."),
    IdentityReason.IDENTITY_UNAVAILABLE: "The account identity could not be obtained. The account is unverified.",
    IdentityReason.IDENTITY_MALFORMED: (
        "The identity service returned an unexpected response. The account is unverified."
    ),
}


class ReadOnlyViolationError(RuntimeError):
    """An operation outside the account identity allowlist was requested. Raised before any client call."""


class AccountIdentityError(RuntimeError):
    """The identity could not be obtained. Carries only a reason code; the message is fixed text."""

    def __init__(self, reason: IdentityReason) -> None:
        super().__init__(REASON_MESSAGES[reason])
        self.reason = reason


class StsClient(Protocol):
    def get_caller_identity(self) -> Mapping[str, Any]: ...


ClientForRole = Callable[[str], StsClient]


def assert_allowed_operation(operation: str) -> None:
    """Refuse every STS operation that is not on the identity allowlist."""
    if operation not in ALLOWED_STS_OPERATIONS:
        raise ReadOnlyViolationError("operation is not on the account identity allowlist")


@dataclass(frozen=True)
class AccountIdentity:
    """A caller identity returned by STS. The account ID is hidden from repr so it cannot reach logs by accident."""

    account_id: str = field(repr=False)


class AccountIdentityAdapter(Protocol):
    def verified_identity(self, role_ref: str) -> AccountIdentity:
        """Return the account the read role reached. Raises AccountIdentityError on any failure."""
        ...


class StsAccountIdentityAdapter:
    """Adapter over an injected STS-shaped client factory. The factory maps a role reference to a client."""

    def __init__(self, client_for_role: ClientForRole) -> None:
        self._client_for_role = client_for_role

    def verified_identity(self, role_ref: str) -> AccountIdentity:
        if _ROLE_REF_RE.fullmatch(role_ref) is None:
            raise AccountIdentityError(IdentityReason.ROLE_REFERENCE_INVALID)
        assert_allowed_operation("GetCallerIdentity")
        try:
            client = self._client_for_role(role_ref)
            account: object = client.get_caller_identity().get("Account")
        except Exception:
            # Client and factory errors may carry account data in their text; they are dropped here.
            raise AccountIdentityError(IdentityReason.IDENTITY_UNAVAILABLE) from None
        if not isinstance(account, str) or _ACCOUNT_ID_RE.fullmatch(account) is None:
            raise AccountIdentityError(IdentityReason.IDENTITY_MALFORMED)
        return AccountIdentity(account_id=account)


@dataclass(frozen=True)
class AccountVerification:
    """The explicit result of one check. It holds the account label reference only, never an account ID."""

    status: IdentityStatus
    reason: IdentityReason
    account_ref: str

    @property
    def message(self) -> str:
        return REASON_MESSAGES[self.reason]


def _result(status: IdentityStatus, reason: IdentityReason, account_ref: str) -> AccountVerification:
    return AccountVerification(status=status, reason=reason, account_ref=account_ref)


def verify_account(
    adapter: AccountIdentityAdapter,
    *,
    account_ref: str,
    read_role_ref: str | None,
    expected_accounts: Mapping[str, str],
) -> AccountVerification:
    """Check that the account reached through the target's read role is the expected account for `account_ref`.

    `expected_accounts` maps an account label reference to its expected 12-digit account ID, from the provider-side
    configuration. Every precondition is checked before any AWS call, so a missing setting never reaches AWS.
    """
    if read_role_ref is None:
        return _result(IdentityStatus.UNVERIFIED, IdentityReason.ROLE_NOT_CONFIGURED, account_ref)
    if _ROLE_REF_RE.fullmatch(read_role_ref) is None:
        return _result(IdentityStatus.UNVERIFIED, IdentityReason.ROLE_REFERENCE_INVALID, account_ref)
    expected = expected_accounts.get(account_ref)
    if expected is None:
        return _result(IdentityStatus.UNVERIFIED, IdentityReason.EXPECTATION_MISSING, account_ref)
    if _ACCOUNT_ID_RE.fullmatch(expected) is None:
        return _result(IdentityStatus.UNVERIFIED, IdentityReason.EXPECTATION_INVALID, account_ref)
    try:
        identity = adapter.verified_identity(read_role_ref)
    except AccountIdentityError as exc:
        return _result(IdentityStatus.UNVERIFIED, exc.reason, account_ref)
    except Exception:
        return _result(IdentityStatus.UNVERIFIED, IdentityReason.IDENTITY_UNAVAILABLE, account_ref)
    if identity.account_id != expected:
        return _result(IdentityStatus.MISMATCH, IdentityReason.ACCOUNT_MISMATCH, account_ref)
    return _result(IdentityStatus.VERIFIED, IdentityReason.MATCHED, account_ref)
