"""E.6-2 and E.6-3: submit_code_diff refuses a change outside the stack directory and a diff over the Stage C limit.
E.9-2: the background executor base class and its NotConfigured implementation (no database).

The workspace is a fake that returns the file list and patch the test chooses. The store is the in-memory store.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

import pytest

from app.domain.request_state import RequestState
from app.domain.submission_rules import MAX_DIFF_BYTES, files_outside_stack, stack_parts
from app.routers.requests_api import DIFF_LIMIT_BYTES
from app.services.background_executor import BackgroundExecutor, NotConfigured, StartOutcome
from app.services.request_queue import RequestQueue
from app.store.requests import InMemoryRequestStore, demo_records

T0 = datetime(2026, 12, 29, 9, 0, tzinfo=UTC)
TTL = timedelta(minutes=15)
REQUEST = "req-0101"


@dataclass
class ScriptedWorkspaces:
    files: tuple[str, ...] = ("stack/dev/main.tf",)
    patch: str = "diff --git a/stack/dev/main.tf b/stack/dev/main.tf\n"
    saved: list[str] = field(default_factory=list)

    def create(self, request_id: str) -> str:
        return request_id

    def remove(self, request_id: str) -> None:
        return None

    def collect_diff(self, request_id: str) -> tuple[tuple[str, ...], str]:
        return self.files, self.patch

    def save_diff(self, request_id: str, patch: str) -> str:
        self.saved.append(request_id)
        return f"_diffs/{request_id}.patch"


def _queue(workspaces: ScriptedWorkspaces, stack_dir: str = "stack/dev") -> RequestQueue:
    return RequestQueue(
        store=InMemoryRequestStore(demo_records()),
        workspaces=workspaces,  # type: ignore[arg-type]
        allowed_projects=frozenset({"proj-demo"}),
        lease_ttl=TTL,
        clock=lambda: T0,
        stack_dir=stack_dir,
    )


def _claim(queue: RequestQueue) -> str:
    _record, token = queue.claim(REQUEST, "agent-a")
    return token


def test_t_e6_01_change_outside_the_stack_directory_is_refused_and_nothing_is_stored() -> None:
    workspaces = ScriptedWorkspaces(files=("stack/dev/main.tf", "other/main.tf"))
    queue = _queue(workspaces)
    token = _claim(queue)

    with pytest.raises(ValueError, match="outside the stack directory"):
        queue.submit_code_diff(REQUEST, token)

    assert workspaces.saved == []
    assert queue.get_configuration(REQUEST, token).state == RequestState.CLAIMED  # the lease and state are unchanged


@pytest.mark.parametrize("name", ["stack/development/main.tf", "stack/dev.tf", ".github/workflows/ci.yml", "main.tf"])
def test_t_e6_01_prefix_and_sibling_paths_are_outside_the_stack(name: str) -> None:
    workspaces = ScriptedWorkspaces(files=(name,))
    queue = _queue(workspaces)
    token = _claim(queue)

    with pytest.raises(ValueError, match="outside the stack directory"):
        queue.submit_code_diff(REQUEST, token)
    assert workspaces.saved == []


def test_t_e6_01_changes_inside_the_stack_directory_are_accepted() -> None:
    workspaces = ScriptedWorkspaces(files=("stack/dev/main.tf", "stack/dev/modules/net/main.tf"))
    queue = _queue(workspaces)
    token = _claim(queue)

    record = queue.submit_code_diff(REQUEST, token)

    assert record.state == RequestState.CODE_READY
    assert workspaces.saved == [REQUEST]


def test_t_e6_02_diff_over_the_size_limit_is_refused_and_nothing_is_stored() -> None:
    workspaces = ScriptedWorkspaces(patch="x" * (MAX_DIFF_BYTES + 1))
    queue = _queue(workspaces)
    token = _claim(queue)

    with pytest.raises(ValueError, match="larger than"):
        queue.submit_code_diff(REQUEST, token)

    assert workspaces.saved == []
    assert queue.get_configuration(REQUEST, token).state == RequestState.CLAIMED


def test_t_e6_02_diff_at_the_size_limit_is_accepted() -> None:
    workspaces = ScriptedWorkspaces(patch="x" * MAX_DIFF_BYTES)
    queue = _queue(workspaces)
    token = _claim(queue)

    assert queue.submit_code_diff(REQUEST, token).state == RequestState.CODE_READY


def test_t_e6_02_the_limit_is_the_same_as_the_stage_c_diff_view() -> None:
    assert MAX_DIFF_BYTES == DIFF_LIMIT_BYTES


def test_the_limit_is_counted_in_bytes_not_characters() -> None:
    workspaces = ScriptedWorkspaces(patch="\u00e9" * (MAX_DIFF_BYTES // 2 + 1))  # two bytes each in UTF-8
    queue = _queue(workspaces)
    token = _claim(queue)

    with pytest.raises(ValueError, match="larger than"):
        queue.submit_code_diff(REQUEST, token)


@pytest.mark.parametrize("bad", ["../outside", "/abs/path", "C:/x", ".git", "-x", "stack/../x"])
def test_stack_directory_must_be_a_relative_folder_inside_the_clone(bad: str) -> None:
    with pytest.raises(ValueError, match="relative folder"):
        stack_parts(bad)


def test_the_whole_clone_is_the_default_stack_directory() -> None:
    assert stack_parts(".") == ()
    assert files_outside_stack(("a/b.tf", "c.tf"), ()) == ()


def test_backslash_separators_are_read_as_folders() -> None:
    assert stack_parts("stack\\dev") == ("stack", "dev")


def test_the_background_executor_base_cannot_be_created_directly() -> None:
    with pytest.raises(TypeError):
        BackgroundExecutor()  # type: ignore[abstract]


def test_not_configured_starts_nothing_and_records_the_reason() -> None:
    outcome = NotConfigured().start(uuid.uuid4())
    assert outcome == StartOutcome(started=False, reason="NotConfigured")
