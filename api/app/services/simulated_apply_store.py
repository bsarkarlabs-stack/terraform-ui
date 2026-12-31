"""Persistence for simulated apply runs (G03). Two adapters with the same rules: memory (unit tests) and SQL.

The SQL adapter uses SQLAlchemy Core against the tables in `apply_operations` and `apply_events` (migration 0030).
It stores ids, statuses, fixed reasons, the plan digest (a hash, never plan content), the commit, the backend, run ids
and integer summaries. It never stores a plan, a state value, a secret or free text.

The platform runs the SQL adapter on PostgreSQL 16. Unit tests run it on SQLite (same SQLAlchemy code path, not a
PostgreSQL test). A PostgreSQL run is still pending: no PostgreSQL server is available on this host.
"""

from __future__ import annotations

import threading
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Engine

from app.services.simulated_apply import Operation, Recovered, TimelineEvent

RECOVERABLE_STATUSES = ("dispatched", "queued", "failed_partial")
DISPATCHED_STATUSES = ("dispatched", "succeeded", "failed_partial", "interrupted")

metadata = sa.MetaData()

apply_operations = sa.Table(
    "apply_operations",
    metadata,
    sa.Column("operation_id", sa.String(32), primary_key=True),
    sa.Column("project_slug", sa.String(64), nullable=False),
    sa.Column("request_id", sa.String(64), nullable=False),
    sa.Column("state_key", sa.String(128), nullable=False),
    sa.Column("status", sa.String(32), nullable=False),
    sa.Column("plan_digest", sa.String(64), nullable=False),
    sa.Column("source_sha", sa.String(40), nullable=False),
    sa.Column("backend", sa.String(128), nullable=False),
    sa.Column("run_id", sa.Integer, nullable=True),
    sa.Column("summary", sa.JSON, nullable=True),
    sa.Column("approval_id", sa.String(64), nullable=True),
    sa.Column("last_event_seq", sa.Integer, nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
)

apply_events = sa.Table(
    "apply_events",
    metadata,
    sa.Column("seq", sa.Integer, primary_key=True, autoincrement=True),
    sa.Column("operation_id", sa.String(32), sa.ForeignKey("apply_operations.operation_id"), nullable=True),
    sa.Column("state_key", sa.String(128), nullable=True),
    sa.Column("event", sa.String(40), nullable=False),
    sa.Column("status", sa.String(32), nullable=False),
    sa.Column("reason", sa.String(64), nullable=True),
    sa.Column("run_id", sa.Integer, nullable=True),
    sa.Column("summary", sa.JSON, nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
)

sa.Index("ix_apply_operations_project", apply_operations.c.project_slug, apply_operations.c.operation_id)
sa.Index("ix_apply_operations_state", apply_operations.c.state_key, apply_operations.c.status)
sa.Index("ix_apply_events_operation", apply_events.c.operation_id, apply_events.c.seq)


def _summary_or_none(summary: Mapping[str, int] | None) -> dict[str, int] | None:
    return dict(summary) if summary is not None else None


def _event_from(row: Mapping[str, Any]) -> TimelineEvent:
    return TimelineEvent(
        seq=int(row["seq"]),
        operation_id=row["operation_id"],
        event=row["event"],
        status=row["status"],
        reason=row["reason"],
        run_id=row["run_id"],
        summary=row["summary"],
    )


class SqlApplyStore:
    """SQLAlchemy Core adapter. One short transaction per call. Keeps no state in the process."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def save_operation(self, op: Operation) -> None:
        now = datetime.now(UTC)
        approval_id = op.approval.approval_id if op.approval is not None and op.run_id is not None else None
        values = {
            "project_slug": op.project_slug,
            "request_id": op.request_id,
            "state_key": op.state_key,
            "status": op.status,
            "plan_digest": op.plan.plan_digest,
            "source_sha": op.plan.source_sha,
            "backend": op.plan.backend,
            "run_id": op.run_id,
            "summary": _summary_or_none(op.summary),
            "approval_id": approval_id,
            "updated_at": now,
        }
        with self._engine.begin() as conn:
            exists = conn.execute(
                sa.select(apply_operations.c.operation_id).where(apply_operations.c.operation_id == op.operation_id)
            ).first()
            if exists is None:
                conn.execute(apply_operations.insert().values(operation_id=op.operation_id, created_at=now, **values))
            else:
                conn.execute(
                    apply_operations.update().where(apply_operations.c.operation_id == op.operation_id).values(**values)
                )

    def append_event(self, event: TimelineEvent, *, state_key: str | None) -> int:
        now = datetime.now(UTC)
        with self._engine.begin() as conn:
            result = conn.execute(
                apply_events.insert().values(
                    operation_id=event.operation_id,
                    state_key=state_key,
                    event=event.event,
                    status=event.status,
                    reason=event.reason,
                    run_id=event.run_id,
                    summary=_summary_or_none(event.summary),
                    created_at=now,
                )
            )
            seq = int(result.inserted_primary_key[0])
            if event.operation_id is not None:
                conn.execute(
                    apply_operations.update()
                    .where(apply_operations.c.operation_id == event.operation_id)
                    .values(last_event_seq=seq)
                )
        return seq

    def set_status(self, operation_id: str, status: str) -> None:
        with self._engine.begin() as conn:
            conn.execute(
                apply_operations.update()
                .where(apply_operations.c.operation_id == operation_id)
                .values(status=status, updated_at=datetime.now(UTC))
            )

    def approval_used(self, approval_id: str) -> bool:
        with self._engine.connect() as conn:
            found = conn.execute(
                sa.select(apply_operations.c.operation_id).where(
                    apply_operations.c.approval_id == approval_id,
                    apply_operations.c.status.in_(DISPATCHED_STATUSES),
                )
            ).first()
        return found is not None

    def timeline(self, project_slug: str, operation_id: str) -> tuple[str, tuple[TimelineEvent, ...]] | None:
        with self._engine.connect() as conn:
            op = conn.execute(
                sa.select(apply_operations.c.status).where(
                    apply_operations.c.operation_id == operation_id,
                    apply_operations.c.project_slug == project_slug,
                )
            ).first()
            if op is None:
                return None
            rows = conn.execute(
                sa.select(apply_events).where(apply_events.c.operation_id == operation_id).order_by(apply_events.c.seq)
            ).mappings()
            events = tuple(_event_from(row) for row in rows)
        return str(op.status), events

    def recover(self) -> list[Recovered]:
        with self._engine.connect() as conn:
            ops = conn.execute(
                sa.select(
                    apply_operations.c.operation_id,
                    apply_operations.c.state_key,
                    apply_operations.c.status,
                    apply_operations.c.last_event_seq,
                ).where(apply_operations.c.status.in_(RECOVERABLE_STATUSES))
            ).all()
            releases = conn.execute(
                sa.select(apply_events.c.seq, apply_events.c.state_key).where(apply_events.c.event == "hold_released")
            ).all()
        records = [
            (int(seq), Recovered("operation", op_id, state_key, status))
            for op_id, state_key, status, seq in ops
            if seq is not None
        ]
        records += [(int(seq), Recovered("release", None, state_key, "released")) for seq, state_key in releases]
        return [record for _, record in sorted(records, key=lambda item: item[0])]


class MemoryApplyStore:
    """In-memory adapter with the same rules. Used by unit tests only. Thread safe."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._ops: dict[str, dict[str, Any]] = {}
        self._events: list[dict[str, Any]] = []

    def save_operation(self, op: Operation) -> None:
        approval_id = op.approval.approval_id if op.approval is not None and op.run_id is not None else None
        with self._lock:
            row = self._ops.setdefault(op.operation_id, {"operation_id": op.operation_id, "last_event_seq": None})
            row.update(
                project_slug=op.project_slug,
                request_id=op.request_id,
                state_key=op.state_key,
                status=op.status,
                plan_digest=op.plan.plan_digest,
                source_sha=op.plan.source_sha,
                backend=op.plan.backend,
                run_id=op.run_id,
                summary=_summary_or_none(op.summary),
                approval_id=approval_id,
            )

    def append_event(self, event: TimelineEvent, *, state_key: str | None) -> int:
        with self._lock:
            seq = len(self._events) + 1
            self._events.append(
                {
                    "seq": seq,
                    "operation_id": event.operation_id,
                    "state_key": state_key,
                    "event": event.event,
                    "status": event.status,
                    "reason": event.reason,
                    "run_id": event.run_id,
                    "summary": _summary_or_none(event.summary),
                }
            )
            if event.operation_id is not None and event.operation_id in self._ops:
                self._ops[event.operation_id]["last_event_seq"] = seq
        return seq

    def set_status(self, operation_id: str, status: str) -> None:
        with self._lock:
            self._ops[operation_id]["status"] = status

    def approval_used(self, approval_id: str) -> bool:
        with self._lock:
            return any(
                row["approval_id"] == approval_id and row["status"] in DISPATCHED_STATUSES for row in self._ops.values()
            )

    def timeline(self, project_slug: str, operation_id: str) -> tuple[str, tuple[TimelineEvent, ...]] | None:
        with self._lock:
            row = self._ops.get(operation_id)
            if row is None or row["project_slug"] != project_slug:
                return None
            events = tuple(_event_from(event) for event in self._events if event["operation_id"] == operation_id)
            return str(row["status"]), events

    def recover(self) -> list[Recovered]:
        with self._lock:
            records = [
                (row["last_event_seq"], Recovered("operation", row["operation_id"], row["state_key"], row["status"]))
                for row in self._ops.values()
                if row["status"] in RECOVERABLE_STATUSES and row["last_event_seq"] is not None
            ]
            records += [
                (event["seq"], Recovered("release", None, event["state_key"], "released"))
                for event in self._events
                if event["event"] == "hold_released"
            ]
        return [record for _, record in sorted(records, key=lambda item: item[0])]
