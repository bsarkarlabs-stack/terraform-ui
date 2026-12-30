"""F.4: one open request per stack.

When create stores a stack_id, a second open request on that stack is refused. The refusal names the other
request code. A target with no stack, or with more than one active stack, leaves stack_id NULL and is not
checked here. Idempotent replay is decided by the caller before this check, and again if a concurrent
create with the same key wins the stack lock.
"""

from __future__ import annotations

import uuid

from fastapi import HTTPException
from sqlalchemy import Connection, select

from app.db.schema import OPEN_REQUEST_STATES, requests, stacks

STACK_CONFLICT = "stack already has open request"


def lock_stack(conn: Connection, stack_id: uuid.UUID) -> None:
    """Serialize creates on one stack for the rest of this transaction."""
    conn.execute(select(stacks.c.id).where(stacks.c.id == stack_id).with_for_update())


def open_request_code_on_stack(conn: Connection, project_id: uuid.UUID, stack_id: uuid.UUID) -> str | None:
    """The code of an open request already stored on this stack, or None."""
    return conn.execute(
        select(requests.c.code)
        .where(
            requests.c.project_id == project_id,
            requests.c.stack_id == stack_id,
            requests.c.state.in_(OPEN_REQUEST_STATES),
        )
        .order_by(requests.c.created_at, requests.c.code)
        .limit(1)
    ).scalar_one_or_none()


def refuse_stack_conflict(other_code: str) -> None:
    raise HTTPException(status_code=409, detail=f"{STACK_CONFLICT} {other_code}")
