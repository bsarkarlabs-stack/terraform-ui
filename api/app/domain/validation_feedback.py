"""Structured validation feedback contract (E.17). Contract only: no MCP or API wiring.

A validator finding is reduced to a fixed shape before the Cursor Agent sees it: a finding code, a rule ID, a
repository-relative path, an optional line, a short message code, a severity and a retryable flag. There is no
free-text field, so raw Terraform content, expression text, variable defaults and absolute paths have nowhere to go.
Every string is also checked for secret-looking values with the B.8 value rules.

Validation errors from pydantic echo the rejected input, so this module never returns or logs them. A refused finding
is only counted.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from app.domain.secret_check import secret_rules_in

FeedbackSeverity = Literal["error", "warning", "info"]

MAX_FINDINGS: Final = 100
MAX_LINE: Final = 1_000_000
MAX_PATH_LENGTH: Final = 255

# Codes are short identifiers, never sentences: lower snake case, at most 64 characters.
_CODE: Final = re.compile(r"[a-z][a-z0-9_]{0,63}")
# Rule IDs keep the upper case of published rule names (for example TF-001 or sbe.no-upgrade).
_RULE_ID: Final = re.compile(r"[A-Za-z][A-Za-z0-9_.\-]{0,63}")
# Repository-relative path: no leading slash, no drive letter, no backslash, no spaces, no quotes, no '='.
_REPO_PATH: Final = re.compile(r"[A-Za-z0-9._\-]+(?:/[A-Za-z0-9._\-]+)*")
_SECRET_CHECKED_FIELDS: Final = ("finding_code", "rule_id", "path", "message_code")
# The only keys a raw finding may contribute. Any other key in a raw mapping is discarded.
FINDING_FIELDS: Final = ("finding_code", "rule_id", "path", "line", "message_code", "severity", "retryable")


class ValidationFinding(BaseModel):
    """One validator finding in its sanitised, allowlisted shape. Strict: no type coercion anywhere."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    finding_code: str = Field(description="Short finding code, lower snake case.")
    rule_id: str = Field(description="Published rule identifier.")
    path: str = Field(description="Repository-relative path, forward slashes, no absolute prefix.")
    line: int | None = Field(default=None, ge=1, le=MAX_LINE, description="Optional 1-based line number.")
    message_code: str = Field(description="Short message code. Never free text.")
    severity: FeedbackSeverity
    retryable: bool

    @field_validator("finding_code", "message_code")
    @classmethod
    def _short_code(cls, value: str) -> str:
        if _CODE.fullmatch(value) is None:
            raise ValueError("code must be lower snake case, 1 to 64 characters")
        return value

    @field_validator("rule_id")
    @classmethod
    def _rule_id(cls, value: str) -> str:
        if _RULE_ID.fullmatch(value) is None:
            raise ValueError("rule ID must start with a letter and use letters, digits, '_', '.' or '-'")
        return value

    @field_validator("path")
    @classmethod
    def _repository_relative(cls, value: str) -> str:
        if len(value) > MAX_PATH_LENGTH or _REPO_PATH.fullmatch(value) is None:
            raise ValueError("path must be repository-relative with no drive, leading slash or backslash")
        if any(segment in (".", "..") for segment in value.split("/")):
            raise ValueError("path must not contain '.' or '..' segments")
        return value

    @model_validator(mode="after")
    def _no_secret_values(self) -> ValidationFinding:
        for name in _SECRET_CHECKED_FIELDS:
            if secret_rules_in(getattr(self, name)):
                raise ValueError("secret-looking value refused")
        return self


class ValidationFeedback(BaseModel):
    """The list returned to the caller, with the number of raw items that were refused."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    findings: list[ValidationFinding] = Field(max_length=MAX_FINDINGS)
    dropped_count: int = Field(ge=0)


def sanitize_findings(raw: Iterable[object]) -> ValidationFeedback:
    """Reduce raw findings to the contract shape.

    Only the allowlisted keys are read, and the model is validated in strict mode, so a string is never coerced into
    a number or a boolean. Items that are not mappings, fail validation, or fall beyond MAX_FINDINGS are counted as
    dropped and their content is not kept. Order of the kept findings is preserved.
    """
    kept: list[ValidationFinding] = []
    dropped = 0
    for item in raw:
        if not isinstance(item, Mapping) or len(kept) >= MAX_FINDINGS:
            dropped += 1
            continue
        payload = {name: item[name] for name in FINDING_FIELDS if name in item}
        try:
            kept.append(ValidationFinding.model_validate(payload, strict=True))
        except ValidationError:
            dropped += 1
    return ValidationFeedback(findings=kept, dropped_count=dropped)
