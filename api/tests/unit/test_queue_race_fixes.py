"""Queue races on the in-memory store (B2, B3). No database, no git, no network.

- B2: a recovery write that loses to a concurrent writer (StoreConflict) is not an error. The request is read again,
  the other writer's record is returned, and this call removes no clone and counts no recovery.
- B3: an orphan clone folder is removed only after a fresh lease check, under the queue lock. A claim that runs while
  the folder is being removed waits, so its new folder is never removed by the recovery pass.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from app.domain.request_state import RequestState
from app.services.request_queue import RequestQueue
from app.store.requests import InMemoryRequestStore, RequestRecord, demo_records

T0 = datetime(2026, 12, 29, 10, 0, tzinfo=UTC)
TTL = timedelta(minutes=15)


class FakeClock:
    def __init__(self) -> None:
        self.now = T0

    def __call__(self) -> datetime:
        return self.now


@dataclass
class FakeWorkspaces:
    """Folders on disk, as the recovery pass sees them. The events list keeps the order of creates and removals."""

    folders: list[str] = field(default_factory=list)
    events: list[str] = field(default_factory=list)
    before_remove: list[str] = field(default_factory=list)  # hooks run before each removal, one per entry

    def create(self, request_id: str) -> str:
        self.events.append(f"create:{request_id}")
        self.folders.append(request_id)
        return request_id

    def remove(self, request_id: str) -> None:
        while self.before_remove:
            self.before_remove.pop(0)(request_id)
        self.events.append(f"remove:{request_id}")
        if request_id in self.folders:
            self.folders.remove(request_id)

    def list_request_folders(self) -> list[str]:
        return list(self.folders)

    def collect_diff(self, request_id: str) -> tuple[tuple[str, ...], str]:
        return ("subnet.tf",), "diff --git a/subnet.tf b/subnet.tf\n"

    def save_diff(self, request_id: str, patch: str) -> str:
        return f"_diffs/{request_id}.patch"


class LostWriteStore(InMemoryRequestStore):
    """The next put is beaten by a concurrent writer: that writer stores the same change first, so this put is stale."""

    def __init__(self) -> None:
        super().__init__(demo_records())
        self.lose_next_write = False

    def put(self, record: RequestRecord) -> RequestRecord:
        if self.lose_next_write:
            self.lose_next_write = False
            super().put(record)  # the concurrent writer wins with the same version
        return super().put(record)  # stale version: StoreConflict


def _queue(store: InMemoryRequestStore, workspaces: FakeWorkspaces, clock: FakeClock) -> RequestQueue:
    return RequestQueue(
        store=store,
        workspaces=workspaces,  # type: ignore[arg-type]
        allowed_projects=frozenset({"proj-demo"}),
        lease_ttl=TTL,
        clock=clock,
    )


def test_b2_a_lost_recovery_write_is_re_read_and_the_sweep_goes_on() -> None:
    clock = FakeClock()
    workspaces = FakeWorkspaces()
    store = LostWriteStore()
    queue = _queue(store, workspaces, clock)
    queue.claim("req-0101", "agent-a")
    clock.now = T0 + TTL + timedelta(seconds=1)
    store.lose_next_write = True

    pending = {record.id: record for record in queue.list_pending()}  # must not raise StoreConflict

    assert pending["req-0101"].state == RequestState.PENDING
    assert pending["req-0101"].lease is None
    assert workspaces.events.count("remove:req-0101") == 0  # the winning writer owns the clone; this call removes none


def test_b2_sweep_all_does_not_count_a_recovery_it_lost() -> None:
    clock = FakeClock()
    workspaces = FakeWorkspaces()
    store = LostWriteStore()
    queue = _queue(store, workspaces, clock)
    queue.claim("req-0101", "agent-a")
    clock.now = T0 + TTL + timedelta(seconds=1)
    store.lose_next_write = True

    result = queue.sweep_all()

    # The lost write is not a recovery of this call. (The folder left behind is an orphan with no lease and may be
    # removed by the orphan pass; that is a separate count.)
    assert result["recovered"] == 0


def test_b3_a_claim_during_orphan_removal_keeps_its_new_folder() -> None:
    """The removal of an orphan folder and a claim for the same request cannot interleave.

    The claim runs in another thread while the recovery pass is removing the folder. It must wait for the queue lock.
    It then creates its own folder after the removal, so the folder that exists at the end belongs to the claim.
    Before the fix a claim could commit its lease and create the folder between the orphan check and the removal.
    """
    clock = FakeClock()
    workspaces = FakeWorkspaces(folders=["req-0101"])
    queue = _queue(InMemoryRequestStore(demo_records()), workspaces, clock)
    claimed: list[str] = []
    worker = threading.Thread(target=lambda: claimed.append(queue.claim("req-0101", "agent-a")[1]))

    def claim_during_removal(request_id: str) -> None:
        worker.start()
        worker.join(timeout=0.5)  # the claim must wait here: the recovery pass holds the queue lock

    workspaces.before_remove.append(claim_during_removal)
    result = queue.sweep_all()
    worker.join(timeout=30)

    assert not worker.is_alive()
    assert result["orphans_removed"] == 1
    assert workspaces.events == ["remove:req-0101", "create:req-0101"]
    assert "req-0101" in workspaces.folders
    assert len(claimed) == 1
    assert queue.get_configuration("req-0101", claimed[0]).state == RequestState.CLAIMED
