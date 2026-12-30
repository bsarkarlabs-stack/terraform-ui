"""E.5 disposable workspace lifecycle, with real local git clones and MOCK content (no network, no AWS).

- T-E5-01: a claimed request's clone is removed on release, on lease expiry, on failure and after a submit.
- T-E5-02: at startup (the first recovery pass) a clone with no live lease is removed.
- A live-leased clone survives startup, and _diffs/ is never removed.
"""

from __future__ import annotations

import asyncio
import logging
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.domain.leases import LeaseError
from app.domain.request_state import RequestState
from app.main import _sweep_loop
from app.services.request_queue import RequestQueue
from app.services.workspace import Workspaces
from app.store.requests import InMemoryRequestStore, StoreConflict, demo_records

T0 = datetime(2026, 12, 29, 10, 0, tzinfo=UTC)
TTL = timedelta(minutes=15)
MOCK_SOURCE_FILE = "main.tf"


class FakeClock:
    def __init__(self) -> None:
        self.now = T0

    def __call__(self) -> datetime:
        return self.now


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(  # noqa: S603 - test helper, list arguments, no shell
        ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid", *args],  # noqa: S607
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
    )


@pytest.fixture
def source(tmp_path: Path) -> Path:
    repo = tmp_path / "source"
    repo.mkdir()
    _git(repo, "init", "-q")
    (repo / MOCK_SOURCE_FILE).write_text("# MOCK source\nterraform {}\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "mock source")
    return repo


@pytest.fixture
def work(tmp_path: Path) -> Path:
    return tmp_path / "work"


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


def _queue(source: Path, work: Path, clock: FakeClock, store: InMemoryRequestStore | None = None) -> RequestQueue:
    return RequestQueue(
        store=store or InMemoryRequestStore(demo_records()),
        workspaces=Workspaces(work, str(source)),
        allowed_projects=frozenset({"proj-demo"}),
        lease_ttl=TTL,
        clock=clock,
    )


def _folder(work: Path, request_id: str) -> Path:
    return work / request_id


# --- T-E5-01 -----------------------------------------------------------------


def test_t_e5_01_release_to_pending_removes_the_clone(source: Path, work: Path, clock: FakeClock) -> None:
    queue = _queue(source, work, clock)
    _, token = queue.claim("req-0101", "agent-a")
    assert (_folder(work, "req-0101") / MOCK_SOURCE_FILE).is_file()

    queue.update_status("req-0101", token, RequestState.PENDING)

    assert not _folder(work, "req-0101").exists()


def test_t_e5_01_failed_removes_the_clone(source: Path, work: Path, clock: FakeClock) -> None:
    queue = _queue(source, work, clock)
    _, token = queue.claim("req-0101", "agent-a")

    queue.update_status("req-0101", token, RequestState.FAILED)

    assert not _folder(work, "req-0101").exists()


def test_t_e5_01_lease_expiry_removes_the_clone(source: Path, work: Path, clock: FakeClock) -> None:
    queue = _queue(source, work, clock)
    queue.claim("req-0101", "agent-a")
    clock.now = T0 + TTL + timedelta(seconds=1)

    queue.list_pending()

    assert not _folder(work, "req-0101").exists()


def test_t_e5_01_submit_removes_the_clone_and_keeps_the_stored_diff(source: Path, work: Path, clock: FakeClock) -> None:
    queue = _queue(source, work, clock)
    _, token = queue.claim("req-0101", "agent-a")
    (_folder(work, "req-0101") / "subnet.tf").write_text('resource "x" "y" {}\n', encoding="utf-8")

    record = queue.submit_code_diff("req-0101", token)

    assert record.state == RequestState.CODE_READY
    assert not _folder(work, "req-0101").exists()
    assert (work / "_diffs" / "req-0101.patch").is_file()


def test_t_e5_01_release_removes_read_only_git_objects(source: Path, work: Path, clock: FakeClock) -> None:
    """Git marks object files read-only. The removal must still succeed (Windows retry path)."""
    queue = _queue(source, work, clock)
    _, token = queue.claim("req-0101", "agent-a")
    objects = list((_folder(work, "req-0101") / ".git" / "objects").rglob("*"))
    assert any(path.is_file() for path in objects)
    for path in objects:
        if path.is_file():
            path.chmod(0o444)

    queue.update_status("req-0101", token, RequestState.PENDING)

    assert not _folder(work, "req-0101").exists()


def test_t_e5_01_a_refused_store_write_keeps_the_clone_of_the_lease_holder(
    source: Path, work: Path, clock: FakeClock
) -> None:
    """Store first, then remove: a refused release must not delete the clone the lease still owns."""

    class RefusingStore(InMemoryRequestStore):
        def put(self, record: object) -> object:  # type: ignore[override]
            if getattr(record, "state", None) == RequestState.PENDING:
                raise StoreConflict("changed by another writer")
            return super().put(record)  # type: ignore[arg-type]

    store = RefusingStore(demo_records())
    queue = _queue(source, work, clock, store=store)
    _, token = queue.claim("req-0101", "agent-a")

    with pytest.raises(LeaseError) as refused:  # a lost write tells the agent that its claim is stale
        queue.update_status("req-0101", token, RequestState.PENDING)

    assert isinstance(refused.value.__cause__, StoreConflict)

    assert _folder(work, "req-0101").is_dir()


def test_t_e5_01_a_folder_that_cannot_be_removed_does_not_fail_the_release(
    source: Path, work: Path, clock: FakeClock, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    queue = _queue(source, work, clock)
    _, token = queue.claim("req-0101", "agent-a")

    def locked(self: Workspaces, request_id: str) -> None:
        raise PermissionError(13, "Permission denied", str(work / request_id))

    monkeypatch.setattr(Workspaces, "remove", locked)
    with caplog.at_level(logging.WARNING, logger="sbe.queue"):
        record = queue.update_status("req-0101", token, RequestState.PENDING)

    assert record.state == RequestState.PENDING
    assert record.lease is None
    messages = " ".join(entry.getMessage() for entry in caplog.records)
    assert "req-0101" in messages
    assert str(work) not in messages  # the log names the type of error, never the local path


# --- T-E5-02 and startup -----------------------------------------------------


def _orphan(work: Path, request_id: str) -> Path:
    folder = _folder(work, request_id)
    (folder / ".git").mkdir(parents=True)
    (folder / "leftover.txt").write_text("from a crashed run", encoding="utf-8")
    return folder


def test_t_e5_02_orphan_clone_is_removed_at_startup(source: Path, work: Path, clock: FakeClock) -> None:
    queue = _queue(source, work, clock)
    orphan = _orphan(work, "req-0303")

    result = queue.sweep_all()

    assert not orphan.exists()
    assert result["orphans_removed"] == 1


def test_t_e5_02_startup_hook_runs_the_first_recovery_pass(source: Path, work: Path, clock: FakeClock) -> None:
    """The API lifespan starts _sweep_loop; its first pass runs before the first sleep."""
    queue = _queue(source, work, clock)
    orphan = _orphan(work, "req-0303")

    async def run_startup() -> None:
        task = asyncio.create_task(_sweep_loop(queue, interval_seconds=3600))
        try:
            for _ in range(200):
                if not orphan.exists():
                    return
                await asyncio.sleep(0.05)
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run_startup())

    assert not orphan.exists()


def test_e5_live_leased_clone_survives_startup(source: Path, work: Path, clock: FakeClock) -> None:
    queue = _queue(source, work, clock)
    _, token = queue.claim("req-0101", "agent-a")

    queue.sweep_all()
    queue.sweep_all()

    assert _folder(work, "req-0101").is_dir()
    assert queue.get_configuration("req-0101", token).lease is not None


def test_e5_expired_lease_clone_is_not_treated_as_live(source: Path, work: Path, clock: FakeClock) -> None:
    """A lease past its expiry is not live. The recovery pass removes what it still finds for that request."""
    queue = _queue(source, work, clock)
    queue.claim("req-0101", "agent-a")
    clock.now = T0 + TTL + timedelta(seconds=1)

    queue.sweep_all()

    assert not _folder(work, "req-0101").exists()


def test_e5_diffs_folder_and_its_patches_survive_startup(source: Path, work: Path, clock: FakeClock) -> None:
    queue = _queue(source, work, clock)
    diffs = work / "_diffs"
    diffs.mkdir(parents=True)
    (diffs / "req-0404.patch").write_text("history", encoding="utf-8")

    queue.sweep_all()

    assert (diffs / "req-0404.patch").read_text(encoding="utf-8") == "history"


def test_e5_orphan_removal_is_logged_by_request_id_without_the_local_path(
    source: Path, work: Path, clock: FakeClock, caplog: pytest.LogCaptureFixture
) -> None:
    queue = _queue(source, work, clock)
    _orphan(work, "req-0303")

    with caplog.at_level(logging.INFO, logger="sbe.queue"):
        queue.sweep_all()

    messages = [entry.getMessage() for entry in caplog.records if "orphan" in entry.getMessage()]
    assert len(messages) == 1
    assert "req-0303" in messages[0]
    assert str(work) not in messages[0]
