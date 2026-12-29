"""Memory store parity with the PostgreSQL store for the request and lease lifecycle (LEASE-1, lifecycle item 5).

The memory store runs only with SBE_STORE=memory in local or test. It must close a lease on submit, refuse a stale
submit with no write, and close an expired lease on a CodeReady request without moving the request back to Pending.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

import pytest

from app.domain.leases import Lease, LeaseError, digest
from app.domain.request_state import RequestState
from app.services.request_queue import RequestQueue
from app.store.requests import InMemoryRequestStore, demo_records

T0 = datetime(2026, 12, 29, 10, 0, tzinfo=UTC)
TTL = timedelta(minutes=15)
CODE = "req-0101"


class FakeClock:
    def __init__(self) -> None:
        self.now = T0

    def __call__(self) -> datetime:
        return self.now


@dataclass
class FakeWorkspaces:
    removed: list[str] = field(default_factory=list)

    def create(self, request_id: str) -> str:
        return request_id

    def remove(self, request_id: str) -> None:
        self.removed.append(request_id)

    def list_request_folders(self) -> list[str]:
        return []

    def collect_diff(self, request_id: str) -> tuple[tuple[str, ...], str]:
        return ("subnet.tf",), "diff --git a/subnet.tf b/subnet.tf\n"

    def save_diff(self, request_id: str, patch: str) -> str:
        return f"_diffs/{request_id}.patch"


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def workspaces() -> FakeWorkspaces:
    return FakeWorkspaces()


def _queue(store: InMemoryRequestStore, clock: FakeClock, workspaces: FakeWorkspaces) -> RequestQueue:
    return RequestQueue(
        store=store,  # type: ignore[arg-type]
        workspaces=workspaces,  # type: ignore[arg-type]
        allowed_projects=frozenset({"proj-demo"}),
        lease_ttl=TTL,
        clock=clock,
    )


def test_memory_submit_closes_the_lease_and_keeps_the_state(clock: FakeClock, workspaces: FakeWorkspaces) -> None:
    store = InMemoryRequestStore(demo_records())
    queue = _queue(store, clock, workspaces)
    _, token = queue.claim(CODE, "agent-mem")

    saved = queue.submit_code_diff(CODE, token)

    assert saved.state == RequestState.CODE_READY
    assert saved.lease is None
    stored = store.get(CODE)
    assert stored is not None
    assert stored.lease is None
    assert stored.diff_ref == f"_diffs/{CODE}.patch"


def test_memory_stale_submit_after_close_is_refused_and_writes_nothing(
    clock: FakeClock, workspaces: FakeWorkspaces
) -> None:
    store = InMemoryRequestStore(demo_records())
    queue = _queue(store, clock, workspaces)
    _, token = queue.claim(CODE, "agent-mem")
    queue.submit_code_diff(CODE, token)
    before = store.get(CODE)
    assert before is not None

    with pytest.raises(LeaseError, match="No active lease"):
        queue.submit_code_diff(CODE, token)
    with pytest.raises(LeaseError, match="No active lease"):
        queue.heartbeat(CODE, token)

    after = store.get(CODE)
    assert after is not None
    assert after.version == before.version
    assert after.state == RequestState.CODE_READY


def test_memory_submit_with_another_lease_token_is_refused(clock: FakeClock, workspaces: FakeWorkspaces) -> None:
    store = InMemoryRequestStore(demo_records())
    queue = _queue(store, clock, workspaces)
    queue.claim(CODE, "agent-mem")
    # A record that holds a lease with a different token digest must not close the stored lease.
    stored = store.get(CODE)
    assert stored is not None
    forged = Lease(request_id=CODE, holder="agent-x", token_digest=digest("other-token"), expires_at=T0 + TTL)
    with pytest.raises(LeaseError, match="does not match"):
        store.put(
            stored.with_changes(
                state=RequestState.CODE_READY,
                lease=forged,
                diff_ref=f"_diffs/{CODE}.patch",
                diff_sha256="a" * 64,
            )
        )
    after = store.get(CODE)
    assert after is not None
    assert after.lease is not None
    assert after.state == RequestState.CLAIMED


def test_memory_expired_lease_on_a_codeready_request_closes_without_requeue(
    clock: FakeClock, workspaces: FakeWorkspaces
) -> None:
    # A CodeReady request whose lease was left open (the state before LEASE-1 closed leases at submit).
    base = next(record for record in demo_records() if record.id == CODE)
    legacy_proof = "legacy-proof-value"
    legacy_lease = Lease(request_id=CODE, holder="agent-legacy", token_digest=digest(legacy_proof), expires_at=T0 + TTL)
    legacy = base.with_changes(
        state=RequestState.CODE_READY,
        lease=legacy_lease,
        diff_ref=f"_diffs/{CODE}.patch",
        diff_sha256="b" * 64,
        changed_files=("subnet.tf",),
        attempts=1,
    )
    store = InMemoryRequestStore([legacy])
    queue = _queue(store, clock, workspaces)

    clock.now = T0 + TTL + timedelta(minutes=1)
    queue.sweep_all()

    after = store.get(CODE)
    assert after is not None
    assert after.state == RequestState.CODE_READY  # never Pending
    assert after.lease is None
    assert after.diff_ref == f"_diffs/{CODE}.patch"  # the revision is kept
    assert after.diff_sha256 == "b" * 64
    assert CODE not in [record.id for record in queue.list_pending()]
    with pytest.raises(LeaseError, match="No active lease"):
        queue.heartbeat(CODE, legacy_proof)


def test_b8_codeready_request_sent_to_needs_correction_can_be_claimed_again_at_once(
    clock: FakeClock, workspaces: FakeWorkspaces
) -> None:
    # B8: the submit closes the lease. A CodeReady request that is sent back to NeedsCorrection holds no lease, so a new
    # claim is not refused with "already claimed" and gets a new token.
    store = InMemoryRequestStore(demo_records())
    queue = _queue(store, clock, workspaces)
    _, first_token = queue.claim(CODE, "agent-mem")
    submitted = queue.submit_code_diff(CODE, first_token)
    assert submitted.state == RequestState.CODE_READY
    assert submitted.lease is None

    stored = store.get(CODE)
    assert stored is not None
    store.put(stored.with_changes(state=RequestState.NEEDS_CORRECTION))

    claimed, second_token = queue.claim(CODE, "agent-mem")

    assert claimed.state == RequestState.CLAIMED
    assert claimed.lease is not None
    assert second_token != first_token
    assert claimed.attempts == 2


class _RevokedNameStore(InMemoryRequestStore):
    """The memory store with one agent name reported as revoked (the PostgreSQL store answers this from sessions)."""

    def __init__(self, records: list, revoked_holder: str) -> None:  # type: ignore[type-arg]
        super().__init__(records)
        self._revoked_holder = revoked_holder

    def agent_revoked(self, project_slug: str, holder: str) -> bool:
        return holder == self._revoked_holder


def test_m1_a_revoked_agent_name_cannot_claim_but_another_agent_can(
    clock: FakeClock, workspaces: FakeWorkspaces
) -> None:
    store = _RevokedNameStore(demo_records(), revoked_holder="agent-revoked")
    queue = _queue(store, clock, workspaces)

    with pytest.raises(LeaseError, match="revoked"):
        queue.claim(CODE, "agent-revoked")
    stored = store.get(CODE)
    assert stored is not None
    assert stored.state == RequestState.PENDING
    assert stored.lease is None

    claimed, token = queue.claim(CODE, "agent-other")
    assert claimed.state == RequestState.CLAIMED
    assert token
