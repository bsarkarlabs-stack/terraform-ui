"""Structured validation errors and the validation retry decision (F10-1, F10-2). Pure rules, no I/O.

The error model carries identifiers only: a check code, a field path relative to the stack directory, a reason code and
a retryable flag. It has no message field, so raw file content, free text and expression text cannot be stored in it.
A field path that is absolute, contains a '.' or '..' segment, or leaves the stack directory is refused.

The retry limit is an owner input that is not decided yet (see the phase file, F10-2). It is therefore never defaulted
here: every caller must pass `max_attempts` explicitly.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Final

_IDENTIFIER_PATTERN: Final = re.compile(r"[a-z][a-z0-9_]{0,63}")
_FIELD_PATTERN: Final = re.compile(r"[A-Za-z0-9_.\-/]{1,200}")


class ValidationModelError(ValueError):
    """Raised when a value breaks a rule of this module. The message names the rule, never the rejected value."""


def _check_field(value: str) -> None:
    if not _FIELD_PATTERN.fullmatch(value):
        raise ValidationModelError("field must be a stack-relative path of letters, digits, '_', '-', '.' and '/'")
    if value.startswith("/"):
        raise ValidationModelError("field must be relative to the stack directory")
    for segment in value.split("/"):
        if segment in ("", ".", ".."):
            raise ValidationModelError("field must not contain empty, '.' or '..' segments")


@dataclass(frozen=True, slots=True)
class ValidationFinding:
    """One failed check, as the MCP response reports it. Identifiers only; no message and no raw content."""

    code: str
    field: str
    reason: str
    retryable: bool

    def __post_init__(self) -> None:
        if not _IDENTIFIER_PATTERN.fullmatch(self.code):
            raise ValidationModelError("code must be a lowercase identifier of at most 64 characters")
        _check_field(self.field)
        if not _IDENTIFIER_PATTERN.fullmatch(self.reason):
            raise ValidationModelError("reason must be a lowercase identifier of at most 64 characters")
        if not isinstance(self.retryable, bool):
            raise ValidationModelError("retryable must be a boolean")

    def to_dict(self) -> dict[str, str | bool]:
        return {"code": self.code, "field": self.field, "reason": self.reason, "retryable": self.retryable}


class RetryOutcome(StrEnum):
    CONTINUE = "continue"
    FAILED = "failed"


class RetryReason(StrEnum):
    RETRY_LIMIT = "retry_limit"


@dataclass(frozen=True, slots=True)
class RetryDecision:
    outcome: RetryOutcome
    reason: RetryReason | None


def _check_count(name: str, value: int, minimum: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ValidationModelError(f"{name} must be an integer of at least {minimum}")


def decide_retry(*, attempts: int, max_attempts: int) -> RetryDecision:
    """Decide whether the next validation submission may run.

    `attempts` is the number of validation runs already recorded for the request. The next submission continues while
    `attempts` is below `max_attempts`. Once `attempts` reaches `max_attempts`, the decision is Failed with reason
    `retry_limit`. The function has no default for `max_attempts`; the caller supplies it.
    """
    _check_count("max_attempts", max_attempts, 1)
    _check_count("attempts", attempts, 0)
    if attempts >= max_attempts:
        return RetryDecision(outcome=RetryOutcome.FAILED, reason=RetryReason.RETRY_LIMIT)
    return RetryDecision(outcome=RetryOutcome.CONTINUE, reason=None)


class RetryLimitReached(ValueError):
    """A submission after the last allowed failed run. The message is safe to show to the agent."""

    def __init__(self, max_attempts: int) -> None:
        super().__init__(
            f"Submission refused: the validation retry limit is reached ({max_attempts} failed runs). "
            "The request is closed as Failed. An operator must review it."
        )


class SubmittedTooSoon(ValueError):
    """A submission inside the minimum interval. It uses no attempt and the lease stays as it was."""

    def __init__(self, retry_after: int) -> None:
        super().__init__(
            f"Submission refused: too soon after the last validation run. Retry after {retry_after} second(s). "
            "Nothing was stored and no attempt was used."
        )
        self.retry_after_seconds = retry_after


def retry_after_seconds(*, last_run_at: datetime | None, now: datetime, minimum_interval: timedelta) -> int:
    """Whole seconds to wait before the next submission (F10-2). 0 means it may run now.

    A last run that is in the future (clocks that differ a little) waits one full interval, never longer.
    """
    if last_run_at is None:
        return 0
    elapsed = max(now - last_run_at, timedelta(0))
    return max(0, math.ceil((minimum_interval - elapsed).total_seconds()))
