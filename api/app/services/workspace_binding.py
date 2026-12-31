"""Per-request workspace binding (E03): source, stack directory and the claiming agent session.

Read-only database lookups. The source follows H5 (resolve_project_source): a project with a repository connection
never falls back to SBE_SOURCE_REPO, and the schema stores no source path for a connection yet, so such a claim is
refused.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import Engine, select

from app.db.schema import leases, projects, requests, stacks, targets
from app.discovery.config import resolve_project_source
from app.discovery.source_registry import linked_path
from app.domain.workspace_mode import DEFAULT_MODE
from app.services.connection_sources import connection_name_for_stack
from app.services.workspace import WorkspaceError


@dataclass(frozen=True)
class SourceBinding:
    source: Path
    stack_dir: str  # "." when the target has no stack on record
    session_id: str | None  # the agent session that holds the open lease
    mode: str = DEFAULT_MODE  # isolated (own clone) or worktree (git worktree of the linked source)
    base_branch: str | None = None  # the branch the dashboard selected on the target: the source of truth for the base


BindingResolver = Callable[[str], SourceBinding]


def database_resolver(engine: Engine, environ: Mapping[str, str]) -> BindingResolver:
    settings = dict(environ)

    def resolve(request_code: str) -> SourceBinding:
        with engine.connect() as conn:
            row = conn.execute(
                select(requests.c.id, requests.c.project_id, requests.c.target_id, requests.c.stack_id).where(
                    requests.c.code == request_code
                )
            ).first()
            if row is None:
                raise WorkspaceError("Workspace cannot be bound: unknown request.")
            connected, linked_name = connection_name_for_stack(conn, row.project_id, row.stack_id)
            query = select(stacks.c.source_dir).where(stacks.c.project_id == row.project_id)
            if row.stack_id is not None:
                query = query.where(stacks.c.id == row.stack_id, stacks.c.status == "active")
            else:
                query = query.where(stacks.c.target_id == row.target_id, stacks.c.status == "active")
            directories = conn.execute(query).scalars().all()
            session_id = conn.execute(
                select(leases.c.agent_session_id).where(leases.c.request_id == row.id, leases.c.released_at.is_(None))
            ).scalar()
            mode = conn.execute(
                select(projects.c.workspace_mode).where(projects.c.id == row.project_id)
            ).scalar() or DEFAULT_MODE
            base_branch = None
            if row.target_id is not None:
                base_branch = conn.execute(select(targets.c.branch).where(targets.c.id == row.target_id)).scalar()
        source = resolve_project_source(
            has_connection=connected, connection_source=linked_path(linked_name, settings), environ=settings
        ).path
        if source is None:
            raise WorkspaceError("No Terraform source is configured for this request's project.")
        if row.stack_id is not None and not directories:
            raise WorkspaceError("The request's stack is not active.")
        if len(directories) > 1:
            raise WorkspaceError("The target has more than one stack and the request names none.")
        stack_dir = directories[0] if directories else "."
        return SourceBinding(
            source,
            stack_dir,
            None if session_id is None else str(session_id),
            str(mode),
            None if base_branch is None else str(base_branch),
        )

    return resolve
