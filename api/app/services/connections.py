"""Connection references and simulated tests (K03). Store a reference name, never a value.

No outside call is made. A simulated test answers unavailable. Retry is recorded in the local audit list.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

from app.discovery.config import has_account_id
from app.domain.secret_check import contains_secret

ConnectionKind = Literal["git", "aws", "workflow", "mcp"]
TestStatus = Literal["available", "unavailable", "not_tested"]

KINDS: frozenset[str] = frozenset({"git", "aws", "workflow", "mcp"})
_LOCK = threading.Lock()
_REFS: dict[tuple[str, str, str], str] = {}
_RESULTS: dict[tuple[str, str, str], ConnectionTestResult] = {}
_AUDIT: list[dict[str, str]] = []
OUTSIDE_CALLS = 0


@dataclass(frozen=True)
class ConnectionTestResult:
    status: TestStatus
    reason: str | None
    checked_at: str | None


class ConnectionRefused(ValueError):
    """The reference is a raw credential, a secret, or belongs to another project."""


def reset_connections() -> None:
    with _LOCK:
        _REFS.clear()
        _RESULTS.clear()
        _AUDIT.clear()
        global OUTSIDE_CALLS
        OUTSIDE_CALLS = 0


def outside_call_count() -> int:
    return OUTSIDE_CALLS


def audit_events() -> list[dict[str, str]]:
    with _LOCK:
        return list(_AUDIT)


def _clean_name(value: str, field: str) -> str:
    name = value.strip()
    if not name or len(name) > 120:
        raise ConnectionRefused(f"{field} must be a short reference name")
    if contains_secret(name) or has_account_id(name) or "://" in name or name.startswith("arn:"):
        raise ConnectionRefused("raw credentials and secret values are refused")
    return name


def save_reference(*, project: str, kind: str, label: str, reference: str) -> dict[str, str]:
    if kind not in KINDS:
        raise ConnectionRefused("unknown connection kind")
    clean_label = _clean_name(label, "label")
    clean_ref = _clean_name(reference, "reference")
    with _LOCK:
        _REFS[(project, kind, clean_label)] = clean_ref
        _RESULTS[(project, kind, clean_label)] = ConnectionTestResult("not_tested", None, None)
    return {"kind": kind, "label": clean_label, "reference": clean_ref}


def list_references(*, project: str) -> list[dict[str, str]]:
    with _LOCK:
        rows = [
            {"kind": kind, "label": label, "reference": reference}
            for (stored_project, kind, label), reference in sorted(_REFS.items())
            if stored_project == project
        ]
    return rows


def _owned(project: str, kind: str, label: str) -> str:
    with _LOCK:
        reference = _REFS.get((project, kind, label))
        if reference is not None:
            return reference
        for stored_project, stored_kind, stored_label in _REFS:
            if stored_kind == kind and stored_label == label and stored_project != project:
                raise ConnectionRefused("reference belongs to another project")
    raise ConnectionRefused("reference is not in this project")


def forget_project_connections(*, project: str) -> int:
    """Drop every reference and stored result of one project (client offboarding). Returns how many were dropped.

    The audit list is kept: a removed reference still has its history. Other projects are not touched."""
    with _LOCK:
        keys = [key for key in _REFS if key[0] == project]
        for key in keys:
            del _REFS[key]
            _RESULTS.pop(key, None)
    return len(keys)


def disconnect_reference(*, project: str, kind: str, label: str) -> None:
    """Remove one reference of this project (K05 disconnect). Only the reference name is removed, never a value.

    A reference that is missing or belongs to another project is refused, and nothing else changes."""
    if kind not in KINDS:
        raise ConnectionRefused("unknown connection kind")
    clean_label = _clean_name(label, "label")
    with _LOCK:
        key = (project, kind, clean_label)
        if key not in _REFS:
            raise ConnectionRefused("reference is not in this project")
        del _REFS[key]
        _RESULTS.pop(key, None)


def simulate_test(*, project: str, kind: str, label: str, retry: bool = False) -> ConnectionTestResult:
    """Return unavailable. This function never opens a network connection."""
    _owned(project, kind, label)
    checked_at = datetime.now(UTC).replace(microsecond=0).isoformat()
    result = ConnectionTestResult("unavailable", "simulated connection test", checked_at)
    with _LOCK:
        _RESULTS[(project, kind, label)] = result
        if retry:
            _AUDIT.append(
                {
                    "project": project,
                    "action": "connection.retry",
                    "kind": kind,
                    "label": label,
                    "outcome": "unavailable",
                }
            )
        else:
            _AUDIT.append(
                {
                    "project": project,
                    "action": "connection.test",
                    "kind": kind,
                    "label": label,
                    "outcome": "unavailable",
                }
            )
    return result
