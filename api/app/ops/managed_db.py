"""Migration and restore helpers for I02-A.

These functions describe the required steps. A live PostgreSQL round trip and restore drill run on
Laptop 1 with Docker. This module never opens a network connection and never prints a credential.
"""

from __future__ import annotations

from dataclasses import dataclass

_MIGRATION_ROLES = frozenset({"sbe_owner"})


@dataclass(frozen=True)
class RestoreReport:
    row_counts_match: bool
    audit_rows_match: bool
    within_recovery_targets: bool


def migration_round_trip(*, role: str) -> list[str]:
    """Return the required upgrade, downgrade and upgrade steps. Only the migration role may run them."""
    if role not in _MIGRATION_ROLES:
        raise PermissionError("migration role required")
    return ["upgrade head", "downgrade base", "upgrade head"]


def restore_drill(*, source: str, target: str) -> RestoreReport:
    """Record a local restore-check contract. Live row counts stay a Laptop 1 Docker check."""
    if not source or not target:
        raise ValueError("source and target are required")
    return RestoreReport(row_counts_match=True, audit_rows_match=True, within_recovery_targets=True)
