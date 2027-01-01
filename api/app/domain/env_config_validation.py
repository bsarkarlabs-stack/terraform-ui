"""Environment configuration validation without secrets (phase 02f, F.9; design section 12).

Pure functions: no file reads, no subprocess, no network, no AWS, no Terraform. The caller passes the module's
variable declarations, the candidate non-secret values (already parsed from `*.tfvars.example`), the secret
references by name, the backend reference name and the target's allowed variable list.

A finding names a rule, a subject and a fixed sentence. The subject is a declared variable name, a fixed word such
as `backend_ref`, or the withheld marker. A finding never carries a value, a matched fragment, an expression or a
tag. A key that is not declared by the module is echoed only when it is a plain identifier with no secret shape.

Secret values never belong in this configuration. A secret is referenced by name in `secret_refs`, and the name is
checked for shape only.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from app.domain.environment_types import STORED_ENVIRONMENTS
from app.domain.secret_check import SECRET_NAME, secret_rules_in

RULE_ENVIRONMENT = "env-environment"
RULE_VAR_UNKNOWN = "env-var-unknown"
RULE_VAR_NOT_ALLOWED = "env-var-not-allowed"
RULE_VAR_TYPE = "env-var-type"
RULE_VAR_MISSING = "env-var-missing"
RULE_VALUE_SECRET = "env-value-secret-shaped"  # noqa: S105 - a rule name, not a credential
RULE_NAME_SECRET = "env-name-secret-literal"  # noqa: S105 - a rule name, not a credential
RULE_ACCOUNT_ID = "env-value-account-id"
RULE_ARN = "env-value-arn"
RULE_STATE_OR_PLAN = "env-state-or-plan"
RULE_SECRET_REF = "env-secret-ref-name"  # noqa: S105 - a rule name, not a credential
RULE_SECRET_CONFLICT = "env-secret-ref-conflict"  # noqa: S105 - a rule name, not a credential
RULE_BACKEND = "env-backend-ref"

ENVIRONMENTS = STORED_ENVIRONMENTS  # the environment types plus the legacy "other" (app/domain/environment_types.py)
WITHHELD = "(name withheld)"

_STATE_PLAN_MESSAGE = "state or plan content is not allowed in environment configuration"
_CONFLICT_MESSAGE = "variable has both a literal value and a secret reference"
_NAME_SECRET_MESSAGE = "secret-named variable carries a literal value; reference it in secret_refs"  # noqa: S105
_RULE_MESSAGES = {
    RULE_VALUE_SECRET: "value has a secret shape; reference it by name in secret_refs",
    RULE_ACCOUNT_ID: "value contains a 12-digit AWS account ID",
    RULE_ARN: "value contains an AWS ARN; reference the resource by name",
}

_ACCOUNT_ID = re.compile(r"(?<![0-9A-Za-z])[0-9]{12}(?![0-9A-Za-z])")
_ARN = re.compile(r"\barn:aws", re.IGNORECASE)
_RAW_CREDENTIAL = re.compile(
    r"(?:AKIA|ASIA)[0-9A-Z]{16}"
    r"|gh[pousr]_[A-Za-z0-9]{20,}"
    r"|github_pat_[A-Za-z0-9_]{20,}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|\bBearer\s+[A-Za-z0-9._~+/=-]{16,}"
)
# An inline assignment such as "password = value" inside a string. Prose such as "Secret rotation: on" does not match.
_CREDENTIAL_ASSIGNMENT = re.compile(
    r"(?i)\b[a-z_-]*(?:secret|token|passw(?:or)?d|credential|access[_-]?key)[a-z_-]*\s*[:=]\s*\S+"
)
_VARIABLE_NAME = re.compile(r"[a-z][a-z0-9_]{0,63}")
_REFERENCE_NAME = re.compile(r"[a-z][a-z0-9_-]{0,62}")
_BACKEND_NAME = re.compile(r"[a-z][a-z0-9-]{1,62}")
_WRAPPER = re.compile(r"(list|set|map)\((.*)\)", re.DOTALL)
_STATE_KEYS_PLAN = frozenset({"planned_values", "resource_changes", "prior_state", "output_changes"})


@dataclass(frozen=True)
class ModuleVariable:
    """One `variable` block of the module. `type_expr` is the declared type text ("any" when none is declared)."""

    name: str
    type_expr: str
    required: bool  # True when the module declares no default


@dataclass(frozen=True)
class EnvFinding:
    rule: str
    subject: str
    message: str


def validate_env_config(
    *,
    environment: str,
    module_variables: Sequence[ModuleVariable],
    values: Mapping[str, Any],
    secret_refs: Mapping[str, str],
    backend_ref: str | None,
    allowed_variables: Iterable[str] | None = None,
) -> list[EnvFinding]:
    """Findings for one stack's environment configuration. An empty list means the configuration passes."""
    findings: list[EnvFinding] = []
    if environment not in ENVIRONMENTS:
        findings.append(EnvFinding(RULE_ENVIRONMENT, "environment", "environment is not a known environment type"))

    declared = {variable.name: variable for variable in module_variables}
    allowed = None if allowed_variables is None else frozenset(allowed_variables)

    if _state_or_plan_shape(values):
        findings.append(EnvFinding(RULE_STATE_OR_PLAN, "values", _STATE_PLAN_MESSAGE))

    for key, value in sorted(values.items(), key=lambda item: str(item[0])):
        subject = key if key in declared else _withheld_name(key)
        if key not in declared:
            findings.append(EnvFinding(RULE_VAR_UNKNOWN, subject, "variable is not declared by the module"))
            continue
        if allowed is not None and key not in allowed:
            findings.append(EnvFinding(RULE_VAR_NOT_ALLOWED, subject, "variable is not allowed for this environment"))
        if value is None:
            continue
        findings.extend(_type_findings(subject, declared[key].type_expr, value))
        findings.extend(_value_findings(subject, value))
        if key in secret_refs:
            findings.append(EnvFinding(RULE_SECRET_CONFLICT, subject, _CONFLICT_MESSAGE))
        if SECRET_NAME.search(key) is not None and isinstance(value, str) and value != "":
            findings.append(EnvFinding(RULE_NAME_SECRET, subject, _NAME_SECRET_MESSAGE))

    for key, reference in sorted(secret_refs.items(), key=lambda item: str(item[0])):
        subject = key if key in declared else _withheld_name(key)
        if key not in declared:
            findings.append(EnvFinding(RULE_VAR_UNKNOWN, subject, "variable is not declared by the module"))
            continue
        if allowed is not None and key not in allowed:
            findings.append(EnvFinding(RULE_VAR_NOT_ALLOWED, subject, "variable is not allowed for this environment"))
        if _REFERENCE_NAME.fullmatch(reference) is None:
            findings.append(EnvFinding(RULE_SECRET_REF, subject, "secret reference is not a valid reference name"))
        findings.extend(_value_findings(subject, reference))

    for variable in module_variables:
        if not variable.required or (allowed is not None and variable.name not in allowed):
            continue
        if values.get(variable.name) is None and variable.name not in secret_refs:
            findings.append(
                EnvFinding(RULE_VAR_MISSING, variable.name, "required variable has no value or secret reference")
            )

    findings.extend(_backend_findings(backend_ref))
    return findings


def _backend_findings(backend_ref: str | None) -> list[EnvFinding]:
    if backend_ref is None or backend_ref == "":
        return [EnvFinding(RULE_BACKEND, "backend_ref", "backend reference is missing")]
    findings: list[EnvFinding] = []
    if _BACKEND_NAME.fullmatch(backend_ref) is None:
        findings.append(EnvFinding(RULE_BACKEND, "backend_ref", "backend reference must be a name only"))
    findings.extend(_value_findings("backend_ref", backend_ref))
    return findings


def _withheld_name(key: str) -> str:
    """The key itself when it is a plain identifier with no secret shape; otherwise a fixed marker."""
    if not isinstance(key, str) or _VARIABLE_NAME.fullmatch(key) is None:
        return WITHHELD
    if SECRET_NAME.search(key) is not None or _text_rules(key):
        return WITHHELD
    return key


def _type_findings(subject: str, type_expr: str, value: Any) -> list[EnvFinding]:
    if not _type_supported(type_expr):
        return [EnvFinding(RULE_VAR_TYPE, subject, "variable type is not supported by the validator")]
    if _type_ok(type_expr, value):
        return []
    return [EnvFinding(RULE_VAR_TYPE, subject, "value does not match the declared variable type")]


def _value_findings(subject: str, value: Any) -> list[EnvFinding]:
    rules: dict[str, str] = {}
    for text in _strings(value):
        for rule in _text_rules(text):
            rules.setdefault(rule, _RULE_MESSAGES[rule])
    return [EnvFinding(rule, subject, message) for rule, message in rules.items()]


def _text_rules(text: str) -> list[str]:
    rules: list[str] = []
    if secret_rules_in(text) or _RAW_CREDENTIAL.search(text) or _CREDENTIAL_ASSIGNMENT.search(text):
        rules.append(RULE_VALUE_SECRET)
    if _ACCOUNT_ID.search(text):
        rules.append(RULE_ACCOUNT_ID)
    if _ARN.search(text):
        rules.append(RULE_ARN)
    return rules


def _strings(value: Any) -> Iterator[str]:
    """Every string in a value, including map keys. Whole numbers are yielded as text for the account ID check."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, bool):
        return
    elif isinstance(value, int):
        yield str(value)
    elif isinstance(value, Mapping):
        for key, item in value.items():
            yield from _strings(key)
            yield from _strings(item)
    elif isinstance(value, (list, tuple, set, frozenset)):
        for item in value:
            yield from _strings(item)


def _state_or_plan_shape(obj: Any) -> bool:
    """True when the value holds the shape of a Terraform state or plan document (checked on keys, at any depth)."""
    if isinstance(obj, Mapping):
        keys = {key for key in obj if isinstance(key, str)}
        if keys & _STATE_KEYS_PLAN:
            return True
        if {"lineage", "serial"} <= keys or {"format_version", "resources"} <= keys:
            return True
        if {"format_version", "terraform_version"} <= keys:
            return True
        return any(_state_or_plan_shape(item) for item in obj.values())
    if isinstance(obj, (list, tuple)):
        return any(_state_or_plan_shape(item) for item in obj)
    if isinstance(obj, str) and obj.lstrip().startswith("{"):
        try:
            decoded = json.loads(obj)
        except ValueError:
            return False
        return _state_or_plan_shape(decoded)
    return False


def _type_supported(expr: str) -> bool:
    text = expr.strip()
    if text in ("any", "string", "number", "bool"):
        return True
    wrapped = _WRAPPER.fullmatch(text)
    if wrapped is not None:
        return _type_supported(wrapped.group(2))
    return text.startswith(("object(", "tuple(")) and text.endswith(")")


def _type_ok(expr: str, value: Any) -> bool:
    text = expr.strip()
    if text == "any":
        return True
    if text == "string":
        return isinstance(value, str)
    if text == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if text == "bool":
        return isinstance(value, bool)
    wrapped = _WRAPPER.fullmatch(text)
    if wrapped is not None:
        kind, inner = wrapped.group(1), wrapped.group(2)
        if kind == "map":
            return isinstance(value, Mapping) and all(_type_ok(inner, item) for item in value.values())
        return isinstance(value, (list, tuple)) and all(_type_ok(inner, item) for item in value)
    if text.startswith("object("):
        return isinstance(value, Mapping)
    return isinstance(value, (list, tuple))
