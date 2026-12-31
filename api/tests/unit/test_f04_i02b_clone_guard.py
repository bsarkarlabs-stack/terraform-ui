"""F04 discard path asks the I02-B clone guard before removal (no database, no git, no network).

The guard is RequestStore.remove_clone_if_unclaimed(request_id, remove). PostgresRequestStore runs remove() only when no
lease is open on the request. The fake store here mirrors that rule on the in-memory store, so the queue's behaviour is
tested without a database. The PostgreSQL semantics themselves are tested by api/tests/db/test_two_process_clone.py.

Host note: importing app.services.request_queue pulls in app.services.validation, which imports hcl2 and regex. On this
Windows host the regex DLL is blocked, so this module fails at collection. That is NOT a pass; the container run is.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

import pytest

from app.domain.request_state import RequestState
from app.services.request_queue import RequestQueue
from app.store.requests import InMemoryRequestStore, RequestRecord, demo_records

T0 = datetime(2026, 12, 31, 10, 0, tzinfo=UTC)
TTL = timedelta(minutes=15)
REQ = "req-0101"


class FakeClock:
    def __call__(self) -> datetime:
        return T0


@dataclass
class FakeWorkspaces:
    """Clone folders on disk. trace keeps the order of creates, removals and guard calls."""

    trace: list[str]
    folders: list[str] = field(default_factory=list)
    remove_error: OSError | None = None

    def create(self, request_id: str) -> str:
        self.trace.append(f"create:{request_id}")
        self.folders.append(request_id)
        return request_id

    def remove(self, request_id: str) -> None:
        self.trace.append(f"remove:{request_id}")
        if self.remove_error is not None:
            raise self.remove_error
        if request_id in self.folders:
            self.folders.remove(request_id)

    def list_request_folders(self) -> list[str]:
        return list(self.folders)

    def collect_diff(self, request_id: str) -> tuple[tuple[str, ...], str]:
        return ("subnet.tf",), "diff --git a/subnet.tf b/subnet.tf\n"

    def save_diff(self, request_id: str, patch: str) -> str:
        return f"_diffs/{request_id}.patch"


class GuardedStore(InMemoryRequestStore):
    """Adds the I02-B guard. remove() runs only when the request holds no lease, as in PostgresRequestStore."""

    def __init__(self, trace: list[str]) -> None:
        super().__init__(demo_records())
        self.trace = trace
        self.fail_claim_write = False
        self.guard_calls = 0

    def remove_clone_if_unclaimed(self, request_id: str, remove: Callable[[], None]) -> bool:
        self.guard_calls += 1
        self.trace.append(f"guard:{request_id}")
        current = self.get(request_id)
        if current is None:
            raise LookupError(f"unknown request {request_id}")
        if current.lease is not None:
            return False
        remove()
        return True

    def put(self, record: RequestRecord) -> RequestRecord:
        # Simulates the claim's second write (the one that records the clone folder) being refused.
        if self.fail_claim_write and record.workspace is not None:
            raise RuntimeError("claim write refused")
        return super().put(record)


def _queue(store: InMemoryRequestStore, workspaces: FakeWorkspaces) -> RequestQueue:
    return RequestQueue(
        store=store,
        workspaces=workspaces,  # type: ignore[arg-type]
        allowed_projects=frozenset({"proj-demo"}),
        lease_ttl=TTL,
        clock=FakeClock(),
        validation_min_interval=timedelta(0),
    )


def test_discard_asks_the_store_first_and_removes_when_no_lease_is_open() -> None:
    trace: list[str] = []
    store = GuardedStore(trace)
    workspaces = FakeWorkspaces(trace=trace, folders=[REQ])
    queue = _queue(store, workspaces)

    queue._discard_workspace(REQ)  # noqa: SLF001 - the one removal path under test

    assert trace == [f"guard:{REQ}", f"remove:{REQ}"]
    assert workspaces.folders == []


def test_discard_keeps_the_clone_when_the_store_refuses_on_an_open_claim(
    caplog: pytest.LogCaptureFixture,
) -> None:
    trace: list[str] = []
    store = GuardedStore(trace)
    workspaces = FakeWorkspaces(trace=trace)
    queue = _queue(store, workspaces)
    queue.claim(REQ, "agent-a")  # the claim holds an open lease and its clone
    trace.clear()

    with caplog.at_level(logging.INFO, logger="sbe.queue"):
        queue._discard_workspace(REQ)  # noqa: SLF001

    assert trace == [f"guard:{REQ}"]  # the store was asked; remove() was never called
    assert workspaces.folders == [REQ]  # the clone stays in place
    assert f"workspace of {REQ} kept" in caplog.text


def test_discard_logs_and_does_not_raise_when_the_folder_cannot_be_removed(caplog: pytest.LogCaptureFixture) -> None:
    trace: list[str] = []
    store = GuardedStore(trace)
    workspaces = FakeWorkspaces(trace=trace, folders=[REQ], remove_error=PermissionError("locked"))
    queue = _queue(store, workspaces)

    with caplog.at_level(logging.WARNING, logger="sbe.queue"):
        queue._discard_workspace(REQ)  # noqa: SLF001

    assert trace == [f"guard:{REQ}", f"remove:{REQ}"]
    assert "could not be removed now" in caplog.text
    assert "locked" not in caplog.text  # only the error type is logged, never its text (local path)


def test_store_without_the_guard_keeps_the_direct_removal() -> None:
    trace: list[str] = []
    store = InMemoryRequestStore(demo_records())
    workspaces = FakeWorkspaces(trace=trace, folders=[REQ])
    queue = _queue(store, workspaces)

    queue._discard_workspace(REQ)  # noqa: SLF001

    assert trace == [f"remove:{REQ}"]


def test_failed_claim_releases_its_lease_before_the_clone_is_removed() -> None:
    trace: list[str] = []
    store = GuardedStore(trace)
    store.fail_claim_write = True
    workspaces = FakeWorkspaces(trace=trace)
    queue = _queue(store, workspaces)

    with pytest.raises(RuntimeError, match="claim write refused"):
        queue.claim(REQ, "agent-a")

    stored = store.get(REQ)
    assert stored is not None
    assert stored.lease is None
    assert stored.state == RequestState.PENDING
    assert workspaces.folders == []  # the guard saw no open lease, so the clone the claim created is removed
    assert trace == [f"create:{REQ}", f"guard:{REQ}", f"remove:{REQ}"]
