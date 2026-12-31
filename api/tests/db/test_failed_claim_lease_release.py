"""F04 / I02-B: a failed claim releases its lease before any clone is removed (PostgreSQL 16).

The claim writes twice: first the lease (compare and set on state_version), then the clone folder. Two failure paths:

1. A refusal of the second write (the one that records the clone folder). The request is given back first (Pending,
   lease released, one request.release audit row), and only then is the clone removed through the guarded removal. The
   guard runs with no open lease, so it removes the folder.
2. The clone creation itself fails. The lease is released before the request returns, and there is no clone to remove.

In both paths nothing is left behind in PostgreSQL state (no open lease, no workspace on the record), and a later
claim of the same request succeeds.

Single process, real PostgreSQL 16 through the owner and runtime engines. Skips only when the owner_engine fixture skips
(TEST_OWNER_DATABASE_URL or TEST_APP_DATABASE_URL is unset).
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from sqlalchemy import Engine, func, select

from app.db.schema import audit_events, leases, requests
from app.services.request_queue import RequestQueue
from app.services.workspace import Workspaces
from app.store.postgres_requests import PostgresRequestStore
from app.store.requests import RequestRecord
from tests.db.stage_b_support import TTL, Clock, audit_actions, make_project, make_source_repo, make_target, queue_for
from tests.db.two_process_worker import seed_request


class RefusingSecondWriteStore(PostgresRequestStore):
    """The claim's second write (the one that records the clone folder) is refused. Every call is traced in order."""

    def __init__(self, engine: Engine, clock: Clock, trace: list[str]) -> None:
        super().__init__(engine, clock=clock)
        self.trace = trace

    def put(self, record: RequestRecord) -> RequestRecord:
        if record.workspace is not None:
            self.trace.append("put:refused")
            raise RuntimeError("claim write refused")
        self.trace.append(f"put:{record.state.value}:{'lease' if record.lease is not None else 'no-lease'}")
        return super().put(record)

    def remove_clone_if_unclaimed(self, request_id: str, remove: Callable[[], None]) -> bool:
        self.trace.append("guard")
        removed = super().remove_clone_if_unclaimed(request_id, remove)
        self.trace.append(f"guard:{'removed' if removed else 'kept'}")
        return removed


def test_refused_second_write_releases_the_lease_before_the_clone_is_removed_and_leaves_no_orphan(
    app_engine: Engine, tmp_path: Path
) -> None:
    source = make_source_repo(tmp_path)
    work = tmp_path / "work"
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    code = seed_request(app_engine, project, target)
    clock = Clock()
    trace: list[str] = []
    store = RefusingSecondWriteStore(app_engine, clock, trace)
    queue = RequestQueue(
        store=store,
        workspaces=Workspaces(work, str(source)),
        allowed_projects=frozenset({project["slug"]}),
        lease_ttl=TTL,
        clock=clock,
    )

    with pytest.raises(RuntimeError, match="claim write refused"):
        queue.claim(code, "agent-0")

    # Order: the lease write, the refused write, the release write, then the guarded removal that sees no open lease.
    assert trace == ["put:Claimed:lease", "put:refused", "put:Pending:no-lease", "guard", "guard:removed"]
    assert not (work / code).exists(), "the clone must be removed after the lease is released"

    after = store.get(code)
    assert after is not None
    assert after.state.value == "Pending"
    assert after.lease is None
    assert after.workspace is None

    with app_engine.connect() as conn:
        request_id = conn.execute(select(requests.c.id).where(requests.c.code == code)).scalar_one()
        open_leases = conn.execute(
            select(func.count())
            .select_from(leases)
            .where(leases.c.request_id == request_id, leases.c.released_at.is_(None))
        ).scalar_one()
        release_reasons = (
            conn.execute(select(leases.c.release_reason).where(leases.c.request_id == request_id)).scalars().all()
        )
        audit = (
            conn.execute(
                select(audit_events.c.action).where(
                    audit_events.c.target_type == "request", audit_events.c.target_id == code
                )
            )
            .scalars()
            .all()
        )
    assert open_leases == 0, "no lease may stay open after a failed claim"
    assert release_reasons == ["released"]
    assert audit.count("request.claim") == 1
    assert audit.count("request.release") == 1

    # The request is not stuck: the next claim succeeds and gets its own clone.
    queue_for(app_engine, work, source, frozenset({project["slug"]}), clock).claim(code, "agent-1")
    assert (work / code).is_dir()


class TracedStore(PostgresRequestStore):
    """Records every put in order, without changing it."""

    def __init__(self, engine: Engine, clock: Clock, trace: list[str]) -> None:
        super().__init__(engine, clock=clock)
        self.trace = trace

    def put(self, record: RequestRecord) -> RequestRecord:
        self.trace.append(f"put:{record.state.value}:{'lease' if record.lease is not None else 'no-lease'}")
        return super().put(record)


class FailingOnceCloneWorkspaces(Workspaces):
    """The first clone creation fails. Later calls behave like the real Workspaces."""

    def __init__(self, root: Path, source: str) -> None:
        super().__init__(root, source)
        self.calls = 0

    def create(self, request_id: str) -> str:
        self.calls += 1
        if self.calls == 1:
            raise RuntimeError("clone creation refused")
        return super().create(request_id)


def test_failed_clone_creation_releases_the_lease_and_the_next_claim_succeeds(
    app_engine: Engine, tmp_path: Path
) -> None:
    source = make_source_repo(tmp_path)
    work = tmp_path / "work"
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    code = seed_request(app_engine, project, target)
    clock = Clock()
    trace: list[str] = []
    store = TracedStore(app_engine, clock, trace)
    queue = RequestQueue(
        store=store,
        workspaces=FailingOnceCloneWorkspaces(work, str(source)),
        allowed_projects=frozenset({project["slug"]}),
        lease_ttl=TTL,
        clock=clock,
    )

    with pytest.raises(RuntimeError, match="clone creation refused"):
        queue.claim(code, "agent-0")

    # Order: the lease write, then the compensating release. No clone exists, so nothing is removed.
    assert trace == ["put:Claimed:lease", "put:Pending:no-lease"]
    assert not (work / code).exists()

    after = store.get(code)
    assert after is not None
    assert after.state.value == "Pending"
    assert after.lease is None
    assert after.workspace is None

    with app_engine.connect() as conn:
        request_id = conn.execute(select(requests.c.id).where(requests.c.code == code)).scalar_one()
        open_leases = conn.execute(
            select(func.count())
            .select_from(leases)
            .where(leases.c.request_id == request_id, leases.c.released_at.is_(None))
        ).scalar_one()
        release_reasons = (
            conn.execute(select(leases.c.release_reason).where(leases.c.request_id == request_id)).scalars().all()
        )
    assert open_leases == 0, "no lease may stay open after a failed clone creation"
    assert release_reasons == ["released"]
    assert audit_actions(app_engine, code).count("request.claim") == 1
    assert audit_actions(app_engine, code).count("request.release") == 1

    queue_for(app_engine, work, source, frozenset({project["slug"]}), clock).claim(code, "agent-1")
    assert (work / code).is_dir()
