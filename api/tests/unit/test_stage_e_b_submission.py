"""Stage E.14 to E.18: submit rules, lease refusals and history (phase 02e). Real local git clones, MOCK content.

- T-E14-02: the workspace repository has exactly one commit (no upstream history is copied into it).
- T-E15-01: the claiming session submits with no approval step.
- T-E15-02: a submit without a valid lease is refused, and nothing is stored.
- T-E18-01: the diff file and the stored revision record survive workspace cleanup.
- T-E18-02: the diff file survives a restart (the startup recovery pass).
- T-E18-03: request events stay intact after a disconnect and a reclaim.

No network, no AWS, no Cursor. The source repository is a temporary folder made by the test.
"""

from __future__ import annotations

import hashlib
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.domain.leases import LeaseError
from app.domain.request_state import RequestState
from app.services.request_queue import RequestQueue
from app.services.workspace import Workspaces
from app.store.requests import InMemoryRequestStore, demo_records

T0 = datetime(2026, 12, 29, 10, 0, tzinfo=UTC)
TTL = timedelta(minutes=15)
PROJECTS = frozenset({"proj-demo"})
REQUEST = "req-0101"
SOURCE_FILE = "main.tf"


class FakeClock:
    def __init__(self) -> None:
        self.now = T0

    def __call__(self) -> datetime:
        return self.now


def _git(cwd: Path, *args: str) -> str:
    completed = subprocess.run(  # noqa: S603 - test helper, list arguments, no shell
        ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid", *args],  # noqa: S607
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
    )
    return completed.stdout


@pytest.fixture
def source(tmp_path: Path) -> Path:
    """A source repository with three commits, so a copied history would show more than one commit."""
    repo = tmp_path / "source"
    repo.mkdir()
    _git(repo, "init", "-q")
    for number in range(3):
        (repo / SOURCE_FILE).write_text(f"# MOCK revision {number}\nterraform {{}}\n", encoding="utf-8")
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", f"mock revision {number}")
    return repo


@pytest.fixture
def work(tmp_path: Path) -> Path:
    return tmp_path / "work"


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


def _queue(
    source: Path, work: Path, clock: FakeClock, store: InMemoryRequestStore | None = None
) -> tuple[RequestQueue, InMemoryRequestStore]:
    memory = store or InMemoryRequestStore(demo_records())
    queue = RequestQueue(
        store=memory,
        workspaces=Workspaces(work, str(source)),
        allowed_projects=PROJECTS,
        lease_ttl=TTL,
        clock=clock,
    )
    return queue, memory


def _change_stack(work: Path) -> None:
    (work / REQUEST / SOURCE_FILE).write_text("# MOCK change\nterraform {}\n", encoding="utf-8")


# --- T-E14-02 ---------------------------------------------------------------------------------------------


def test_t_e14_02_workspace_repository_has_exactly_one_commit(source: Path, work: Path) -> None:
    """E.14-3 T-E14-02: the workspace is a repository with one commit; the three upstream commits are not copied."""
    Workspaces(work, str(source)).create(REQUEST)
    commits = _git(work / REQUEST, "rev-list", "--count", "HEAD").strip()
    assert commits == "1"


# --- T-E15-01 and T-E15-02 --------------------------------------------------------------------------------


def test_t_e15_01_claiming_session_submits_without_an_approval_step(source: Path, work: Path, clock: FakeClock) -> None:
    """E.15-3 T-E15-01: the claiming session submits; no approval record is needed and the state is CodeReady."""
    queue, _ = _queue(source, work, clock)
    _, token = queue.claim(REQUEST, "agent-a")
    _change_stack(work)
    saved = queue.submit_code_diff(REQUEST, token)
    assert saved.state == RequestState.CODE_READY
    assert saved.changed_files == (SOURCE_FILE,)


def test_t_e15_02_submit_without_a_valid_lease_is_refused_and_stores_nothing(
    source: Path, work: Path, clock: FakeClock
) -> None:
    """E.15-3 T-E15-02: no lease, a wrong token and an expired lease are each refused; no diff is stored."""
    queue, store = _queue(source, work, clock)
    with pytest.raises(LeaseError):
        queue.submit_code_diff(REQUEST, "no-lease-token")  # nobody has claimed the request

    _, token = queue.claim(REQUEST, "agent-a")
    _change_stack(work)
    with pytest.raises(LeaseError):
        queue.submit_code_diff(REQUEST, "not-the-holder-token")

    clock.now = T0 + TTL  # the lease has run out; agent-a sent nothing
    with pytest.raises(LeaseError):
        queue.submit_code_diff(REQUEST, token)

    stored = store.get(REQUEST)
    assert stored is not None
    assert stored.state == RequestState.PENDING
    assert stored.diff_sha256 is None
    assert stored.diff_ref is None


# --- T-E18-01, T-E18-02 and T-E18-03 ----------------------------------------------------------------------


def test_t_e18_01_diff_file_and_revision_record_survive_workspace_cleanup(
    source: Path, work: Path, clock: FakeClock
) -> None:
    """E.18-3 T-E18-01: after submit the clone is gone, but the diff file and the record still match the stored hash."""
    queue, store = _queue(source, work, clock)
    _, token = queue.claim(REQUEST, "agent-a")
    _change_stack(work)
    saved = queue.submit_code_diff(REQUEST, token)

    assert not (work / REQUEST).exists()  # workspace cleanup ran
    assert saved.diff_ref is not None
    assert saved.diff_ref.startswith("_diffs/")
    diff_file = work / saved.diff_ref
    assert diff_file.is_file()
    assert saved.diff_sha256 is not None
    assert hashlib.sha256(diff_file.read_bytes()).hexdigest() == saved.diff_sha256

    stored = store.get(REQUEST)
    assert stored is not None
    assert stored.diff_ref == saved.diff_ref
    assert stored.diff_sha256 == saved.diff_sha256
    assert stored.changed_files == (SOURCE_FILE,)


def test_t_e18_02_diff_file_survives_a_restart(source: Path, work: Path, clock: FakeClock) -> None:
    """E.18-3 T-E18-02: a new queue over the same folders runs the startup recovery pass; the diff file is unchanged."""
    queue, store = _queue(source, work, clock)
    _, token = queue.claim(REQUEST, "agent-a")
    _change_stack(work)
    saved = queue.submit_code_diff(REQUEST, token)
    assert saved.diff_ref is not None
    before = (work / saved.diff_ref).read_bytes()

    restarted = RequestQueue(
        store=store,
        workspaces=Workspaces(work, str(source)),
        allowed_projects=PROJECTS,
        lease_ttl=TTL,
        clock=clock,
    )
    summary = restarted.sweep_all()

    assert summary["orphans_removed"] == 0
    assert (work / saved.diff_ref).read_bytes() == before


def test_t_e18_03_request_events_stay_intact_after_disconnect_and_reclaim(
    source: Path, work: Path, clock: FakeClock
) -> None:
    """E.18-3 T-E18-03: agent-a's progress event survives its lease expiring and agent-b claiming the request."""
    queue, store = _queue(source, work, clock)
    _, token_a = queue.claim(REQUEST, "agent-a")
    queue.report_progress(REQUEST, token_a, "reading the stack", 10)
    before = list(store.events)
    assert len(before) == 1

    clock.now = T0 + TTL  # agent-a disconnects: no heartbeat, no renewal, the lease runs out
    _, token_b = queue.claim(REQUEST, "agent-b")  # recovery returns the request to Pending, then the claim
    queue.report_progress(REQUEST, token_b, "picked up after the reclaim", None)

    assert store.events[: len(before)] == before
    assert [event[2] for event in store.events] == ["agent-a", "agent-b"]
