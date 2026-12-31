"""F.4: one open request per stack.

When create stores a stack_id, a second open request on that stack is refused. D-041 governs what the refusal
says: the same actor that holds the open request is told its code (the 409 names it, and C02 shows it); any other
actor gets the generic 409 text, byte-identical for every holder, with no code, state, summary or origin of the
holder. The refusal itself is raised in requests_db.py, which decides the actor. A target with no stack, or with
more than one active stack, leaves stack_id NULL and is not checked here. Idempotent replay is decided by the
caller before this check, and again if a concurrent create with the same key wins the stack lock.
"""

from __future__ import annotations

import uuid

from sqlalchemy import Connection, select

from app.db.schema import stacks

STACK_CONFLICT = "stack already has open request"


def lock_stack(conn: Connection, stack_id: uuid.UUID) -> None:
    """Serialize creates on one stack for the rest of this transaction."""
    conn.execute(select(stacks.c.id).where(stacks.c.id == stack_id).with_for_update())
