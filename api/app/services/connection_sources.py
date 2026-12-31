"""Which repository connection a request or project uses, and the local source name it is linked to (D6).

Read-only. The name comes from the connection row; the path comes only from the operator's source registry.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import Connection, select

from app.db.schema import repository_connections, stacks


def connection_name_for_stack(
    conn: Connection, project_id: uuid.UUID, stack_id: uuid.UUID | None
) -> tuple[bool, str | None]:
    """(has a repository connection, linked source name). A stack's own connection wins. Otherwise the project's
    connection is used only when it is the project's only one; with several and no stack link, nothing is linked."""
    rows = conn.execute(
        select(repository_connections.c.id, repository_connections.c.source_name).where(
            repository_connections.c.project_id == project_id
        )
    ).all()
    if not rows:
        return False, None
    if stack_id is not None:
        linked: Any = conn.execute(
            select(stacks.c.repository_connection_id).where(stacks.c.id == stack_id, stacks.c.project_id == project_id)
        ).scalar()
        if linked is not None:
            for row in rows:
                if row.id == linked:
                    return True, row.source_name
            return True, None
    if len(rows) == 1:
        return True, rows[0].source_name
    return True, None
