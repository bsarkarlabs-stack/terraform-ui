"""Secret references: a name and a fingerprint, never the value (SI-6.4, contract C5)."""

from __future__ import annotations

import threading
from dataclasses import dataclass


class ReferenceRevokedError(Exception):
    """The named reference was revoked and must not be resolved."""

    def __init__(self, name: str) -> None:
        super().__init__("reference revoked")
        self.name = name


class ReferenceNotFoundError(Exception):
    """No reference is stored under that name."""

    def __init__(self, name: str) -> None:
        super().__init__("reference not found")
        self.name = name


@dataclass(frozen=True)
class SecretReference:
    name: str
    fingerprint: str
    revoked: bool = False


_lock = threading.Lock()
_references: dict[tuple[str, str], SecretReference] = {}
_CONTRACT_PROJECT = ""


def _key(project: str, name: str) -> tuple[str, str]:
    return (project, name)


def reset_references() -> None:
    """Clear the in-memory reference table. Tests use this; production process restart does the same."""
    with _lock:
        _references.clear()


def store_reference(name: str, fingerprint: str, *, project: str = _CONTRACT_PROJECT) -> SecretReference:
    """Record or replace a live reference. A later write of the same name clears a previous revocation."""
    record = SecretReference(name=name, fingerprint=fingerprint, revoked=False)
    with _lock:
        _references[_key(project, name)] = record
    return record


def resolve_reference(name: str, *, project: str = _CONTRACT_PROJECT) -> SecretReference:
    """Return the live reference. A revoked name is refused. The value is never stored here."""
    with _lock:
        record = _references.get(_key(project, name))
    if record is None:
        raise ReferenceNotFoundError(name)
    if record.revoked:
        raise ReferenceRevokedError(name)
    return record


def revoke_reference(name: str, *, project: str = _CONTRACT_PROJECT) -> None:
    """Mark the reference revoked. Resolving it afterwards raises ReferenceRevokedError."""
    with _lock:
        key = _key(project, name)
        record = _references.get(key)
        if record is None:
            _references[key] = SecretReference(name=name, fingerprint="", revoked=True)
            return
        _references[key] = SecretReference(name=record.name, fingerprint=record.fingerprint, revoked=True)


def list_references(*, project: str = _CONTRACT_PROJECT) -> tuple[SecretReference, ...]:
    """Live references for one project only: name and fingerprint. Revoked names are omitted."""
    with _lock:
        return tuple(
            record
            for (stored_project, _), record in _references.items()
            if stored_project == project and not record.revoked
        )
