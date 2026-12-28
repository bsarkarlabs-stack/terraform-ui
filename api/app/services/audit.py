"""Append-only audit writes (B.8).

Every denial is recorded. Writes that change data are recorded in the same transaction as the change.
Only allow-listed detail keys with short scalar values are stored, so raw input, tokens, lease values and
secret-looking text never reach the audit table. The table is append-only at the database level too.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import Connection, insert

from app.db.schema import audit_events

DETAIL_KEYS = frozenset({"permission", "role", "origin", "state", "reason", "count", "code"})
MAX_TEXT = 120


def clean_detail(detail: dict[str, Any] | None) -> dict[str, Any]:
    if not detail:
        return {}
    cleaned: dict[str, Any] = {}
    for key, value in detail.items():
        if key not in DETAIL_KEYS:
            continue
        if isinstance(value, bool | int):
            cleaned[key] = value
        elif isinstance(value, str):
            cleaned[key] = value[:MAX_TEXT]
    return cleaned


def record(
    conn: Connection,
    *,
    project_id: uuid.UUID | None,
    actor_type: str,
    actor_id: str,
    action: str,
    outcome: str,
    target_type: str | None = None,
    target_id: str | None = None,
    request_id: uuid.UUID | None = None,
    detail: dict[str, Any] | None = None,
) -> None:
    conn.execute(
        insert(audit_events).values(
            project_id=project_id,
            actor_type=actor_type,
            actor_id=actor_id[:128],
            action=action[:64],
            outcome=outcome,
            target_type=target_type[:32] if target_type else None,
            target_id=target_id[:128] if target_id else None,
            request_id=request_id,
            detail=clean_detail(detail),
        )
    )
