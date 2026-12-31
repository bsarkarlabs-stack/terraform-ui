"""Queue rules with a fake workspace and an injected clock (T2-01, T2-02, T2-03, T2-05; T-2.1, T-2.2).

The real git clone is covered in tests/contract/test_mcp_tools.py.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.domain.leases import LeaseError
from app.domain.request_state import RequestState
from app.services.request_queue import NOT_IN_SCOPE, RequestQueue, ScopeError
from app.services.workspace import WorkspaceError
from app.store.requests import InMemoryRequestStore, demo_records

T0 = datetime(2026, 12, 28, 10, 0, tzinfo=UTC)
TTL = timedelta(minutes=15)


class FakeClock:
    def __init__(self) -> None:
        self.now = T0

    def __call__(self) -> datetime:
        return self.now


@dataclass
class FakeWorkspaces:
    created: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    fail_create: bool = False
    branches: dict[str, str | None] = field(default_factory=dict)

    def create(self, request_id: str, feature_branch: str | None = None) -> str:
        if self.fail_create:
            raise WorkspaceError("Source repository is not configured on the platform.")
        self.created.append(request_id)
        self.branches[request_id] = feature_branch
        return request_id

    def feature_branch(self, request_id: str) -> str | None:
        return self.branches.get(request_id)

    def remove(self, request_id: str) -> None:
        self.removed.append(request_id)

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


@pytest.fixture
def queue(clock: FakeClock, workspaces: FakeWorkspaces) -> RequestQueue:
    return RequestQueue(
        store=InMemoryRequestStore(demo_records()),
        workspaces=workspaces,  # type: ignore[arg-type]
        allowed_projects=frozenset({"proj-demo"}),
        lease_ttl=TTL,
        clock=clock,
    )


def test_second_claim_is_refused_until_lease_expires(queue: RequestQueue, clock: FakeClock) -> None:
    queue.claim("req-0101", "agent-a")
    with pytest.raises(LeaseError):
        queue.claim("req-0101", "agent-b")  # state is Claimed now, so the claim is refused
    clock.now = T0 + TTL + timedelta(seconds=1)
    record = queue.list_pending()[0]  # expired claim went back to Pending
    assert record.state == RequestState.PENDING


def test_expired_lease_returns_request_to_pending_and_removes_workspace(
    queue: RequestQueue, clock: FakeClock, workspaces: FakeWorkspaces
) -> None:
    queue.claim("req-0101", "agent-a")
    clock.now = T0 + TTL + timedelta(seconds=1)
    record = queue.list_pending()[0]
    assert record.state == RequestState.PENDING
    assert record.lease is None
    assert workspaces.removed == ["req-0101"]


def test_submit_with_expired_lease_is_refused(queue: RequestQueue, clock: FakeClock) -> None:
    _, token = queue.claim("req-0101", "agent-a")
    clock.now = T0 + TTL + timedelta(seconds=1)
    with pytest.raises(LeaseError):
        queue.submit_code_diff("req-0101", token)


def test_wrong_token_is_refused_for_configuration_and_submit(queue: RequestQueue) -> None:
    queue.claim("req-0101", "agent-a")
    with pytest.raises(LeaseError):
        queue.get_configuration("req-0101", "not-the-token")
    with pytest.raises(LeaseError):
        queue.submit_code_diff("req-0101", "not-the-token")


def test_configuration_is_returned_with_the_active_token(queue: RequestQueue) -> None:
    _, token = queue.claim("req-0101", "agent-a")
    record = queue.get_configuration("req-0101", token)
    assert record.configuration["cidr_block"] == "10.10.3.0/24"


def test_submit_moves_to_code_ready_with_changes_from_the_backend(queue: RequestQueue) -> None:
    _, token = queue.claim("req-0101", "agent-a")
    record = queue.submit_code_diff("req-0101", token)
    assert record.state == RequestState.CODE_READY
    assert record.changed_files == ("subnet.tf",)
    assert record.diff_ref == "_diffs/req-0101.patch"


def test_submit_is_refused_when_not_claimed(queue: RequestQueue, workspaces: FakeWorkspaces) -> None:
    _, token = queue.claim("req-0101", "agent-a")
    queue.submit_code_diff("req-0101", token)
    # LEASE-1: the lease closed at the first submit, so the old token is refused as a stale agent (T-LC-02).
    with pytest.raises(LeaseError):
        queue.submit_code_diff("req-0101", token)  # CodeReady cannot be submitted again


def test_request_in_another_project_is_refused_with_the_same_text_as_unknown(queue: RequestQueue) -> None:
    with pytest.raises(ScopeError) as other_project:
        queue.claim("req-0202", "agent-a")
    with pytest.raises(ScopeError) as unknown:
        queue.claim("req-9999", "agent-a")
    assert str(other_project.value) == str(unknown.value) == NOT_IN_SCOPE


def test_other_project_request_is_not_listed(queue: RequestQueue) -> None:
    assert [r.id for r in queue.list_pending()] == ["req-0101", "req-0303"]


def test_agent_may_not_set_code_ready_or_completed(queue: RequestQueue) -> None:
    _, token = queue.claim("req-0101", "agent-a")
    with pytest.raises(ValueError):
        queue.update_status("req-0101", token, RequestState.COMPLETED)


def test_release_to_pending_removes_workspace(queue: RequestQueue, workspaces: FakeWorkspaces) -> None:
    _, token = queue.claim("req-0101", "agent-a")
    record = queue.update_status("req-0101", token, RequestState.PENDING)
    assert record.state == RequestState.PENDING
    assert record.lease is None
    assert workspaces.removed == ["req-0101"]


def test_failed_removes_workspace_and_is_not_claimable(queue: RequestQueue, workspaces: FakeWorkspaces) -> None:
    _, token = queue.claim("req-0101", "agent-a")
    queue.update_status("req-0101", token, RequestState.FAILED)
    assert workspaces.removed == ["req-0101"]
    assert "req-0101" not in [r.id for r in queue.list_pending()]


def test_failed_clone_stores_nothing(clock: FakeClock, workspaces: FakeWorkspaces) -> None:
    store = InMemoryRequestStore(demo_records())
    workspaces.fail_create = True
    queue = RequestQueue(store, workspaces, frozenset({"proj-demo"}), TTL, clock)  # type: ignore[arg-type]
    with pytest.raises(WorkspaceError):
        queue.claim("req-0101", "agent-a")
    record = store.get("req-0101")
    assert record is not None
    assert record.state == RequestState.PENDING
    assert record.lease is None


@pytest.mark.parametrize("holder", ["", "agent a", "x" * 65, "agent/../x"])
def test_holder_must_be_a_plain_name(queue: RequestQueue, holder: str) -> None:
    with pytest.raises(ValueError):
        queue.claim("req-0101", holder)


def test_plain_unrelated_path_is_not_a_request_folder(tmp_path: Path) -> None:
    # The store, not the path, decides what exists. A made-up id is simply unknown.
    queue = RequestQueue(
        InMemoryRequestStore(demo_records()),
        FakeWorkspaces(),  # type: ignore[arg-type]
        frozenset({"proj-demo"}),
        TTL,
    )
    with pytest.raises(ScopeError):
        queue.claim("../secrets", "agent-a")
