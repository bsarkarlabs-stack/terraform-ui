"""Shared builder for the correction-loop tests (E.17, F.10) on real PostgreSQL 16.

The Cursor agent is SIMULATED. Git, PostgreSQL and the MCP tools are real. The source is a disposable local repository
made from the existing benign fixtures; a request change is a comment, so no Terraform is authored here.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, insert, select

from app.db.schema import audit_events, code_revisions, leases, requests, stacks, validation_results
from app.services.activity import ActivityLog
from app.services.request_queue import RequestQueue
from app.services.validation import ValidationInput
from app.services.workspace import Workspaces
from app.services.workspace_binding import database_resolver
from app.store.postgres_requests import PostgresRequestStore
from tests.db.helpers import uid
from tests.db.stage_b_support import GOOD_CONFIG, TTL, Clock, build_agent_mcp, call_tool, make_project, make_target
from tests.validation_support import STACK, make_source

INTERVAL = timedelta(seconds=30)


@dataclass
class Loop:
    engine: Engine
    queue: RequestQueue
    mcp: Any
    clock: Clock
    source: Path
    work: Path
    project: dict[str, Any]
    created: int = 0

    def target(self, stack: str = STACK) -> dict[str, Any]:
        """A target of the project that is bound to one stack folder."""
        target = make_target(self.engine, self.project)
        with self.engine.begin() as conn:
            conn.execute(insert(stacks).values(project_id=self.project["id"], target_id=target["id"], source_dir=stack))
        return target

    def create(self, target: dict[str, Any]) -> str:
        self.created += 1  # an identical open request on one target is refused, so each one differs
        code: str = self.call(
            "create_request_from_cursor",
            project_slug=self.project["slug"],
            holder="cursor-owner",
            target_key=target["key"],
            operation="create",
            resource_type="aws_subnet",
            summary="Correction loop test",
            configuration={**GOOD_CONFIG, "cidr_block": f"10.10.{self.created}.0/24"},
            idempotency_key=f"f4-{uid()}",
        )["code"]
        return code

    def claimed(self, target: dict[str, Any] | None = None) -> str:
        code = self.create(target or self.target())
        self.call("claim_request", request_id=code, holder="cursor-owner")
        return code

    def call(self, name: str, *, agent: str | None = None, **arguments: Any) -> Any:
        return call_tool(self.mcp, name, agent=agent, **arguments)

    def submit(self, code: str, agent: str | None = None) -> Any:
        return self.call("submit_code_diff", agent=agent, request_id=code)

    def edit(self, code: str, text: str, name: str = "request.tf", stack: str = STACK) -> None:
        (self.work / code / stack / name).write_bytes(f"# {text}\n".encode())

    def break_stack(self, code: str, text: str = "MOCK broken revision") -> None:
        """Replace the root file with a comment: the folder is then no root stack and the pre-init check fails."""
        self.edit(code, text, "main.tf")

    def repair_stack(self, code: str) -> None:
        (self.work / code / STACK / "main.tf").write_bytes((self.source / STACK / "main.tf").read_bytes())
        self.edit(code, "MOCK corrected revision")

    def next_interval(self) -> None:
        # Runs carry the database time, which moves on during a test while the queue clock stands still.
        self.clock.advance(INTERVAL + timedelta(minutes=2))

    def request(self, code: str) -> Any:
        with self.engine.connect() as conn:
            return conn.execute(select(requests).where(requests.c.code == code)).one()

    def runs(self, code: str) -> list[Any]:
        return self._rows(validation_results, code, validation_results.c.created_at)

    def revisions(self, code: str) -> list[Any]:
        return self._rows(code_revisions, code, code_revisions.c.sequence)

    def open_leases(self, code: str) -> list[Any]:
        return [row for row in self._rows(leases, code, leases.c.expires_at) if row.released_at is None]

    def validation_audit(self, code: str) -> list[dict[str, Any]]:
        rows = self._rows(audit_events, code, audit_events.c.id)
        return [row.detail for row in rows if row.action == "request.validate"]

    def _rows(self, table: Any, code: str, order: Any) -> list[Any]:
        row_id = self.request(code).id
        with self.engine.connect() as conn:
            return list(conn.execute(select(table).where(table.c.request_id == row_id).order_by(order)).all())


def make_loop(
    engine: Engine,
    root: Path,
    *,
    max_attempts: int = 3,
    interval: timedelta = INTERVAL,
    validate: Callable[[ValidationInput], object] | None = None,
    extra: dict[str, bytes] | None = None,
) -> Loop:
    project = make_project(engine)
    source = make_source(root, extra=extra)
    work = root / "work"
    clock = Clock()
    queue = RequestQueue(
        PostgresRequestStore(engine, clock=clock),
        Workspaces(work, str(source), database_resolver(engine, {"APP_ENV": "local", "SBE_SOURCE_REPO": str(source)})),
        frozenset({project["slug"]}),
        TTL,
        clock,
        max_attempts=max_attempts,
        validation_min_interval=interval,
    )
    mcp = build_agent_mcp(queue, ActivityLog(work), engine, validate=validate)
    return Loop(engine, queue, mcp, clock, source, work, project)
