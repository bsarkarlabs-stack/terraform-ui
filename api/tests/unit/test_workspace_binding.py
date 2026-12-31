"""T-E03: the disposable workspace is bound to its base commit, stack directory, session and diff reference."""

from __future__ import annotations

import hashlib
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from app.services.workspace import WorkspaceError, Workspaces
from app.services.workspace_binding import SourceBinding

REQUEST = "req-0101"


def git(cwd: Path, *args: str) -> str:
    identity = ["-c", "user.name=t", "-c", "user.email=t@sbe.invalid", "-c", "core.autocrlf=false"]
    done = subprocess.run(["git", *identity, *args], cwd=cwd, capture_output=True, check=True)  # noqa: S603, S607
    return done.stdout.decode("utf-8").strip()


class Resolver:
    def __init__(self, source: Path) -> None:
        self.value = SourceBinding(source=source, stack_dir="network", session_id="session-a")

    def __call__(self, request_code: str) -> SourceBinding:
        return self.value


@pytest.fixture
def source(tmp_path: Path) -> Path:
    repo = tmp_path / "source"
    (repo / "network").mkdir(parents=True)
    (repo / "network" / "notes.txt").write_bytes(b"one\n")
    (repo / "shared.txt").write_bytes(b"shared\n")
    git(repo, "init", "-q", "-b", "main")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    return repo


def claimed(tmp_path: Path, source: Path) -> tuple[Workspaces, Resolver, Path]:
    resolver = Resolver(source)
    workspaces = Workspaces(tmp_path / "work", None, resolver)
    return workspaces, resolver, workspaces.root / workspaces.create(REQUEST)


def test_binding_records_base_stack_session_and_diff_reference(tmp_path: Path, source: Path) -> None:
    workspaces, _, clone = claimed(tmp_path, source)
    head = git(source, "rev-parse", "HEAD")
    (clone / "network" / "notes.txt").write_bytes(b"two\n")

    files, patch = workspaces.collect_diff(REQUEST)
    ref = workspaces.save_diff(REQUEST, patch)
    workspaces.remove(REQUEST)

    assert files == ("network/notes.txt",)
    assert workspaces.binding(REQUEST) == {
        "source": str(source),
        "base_branch": "main",
        "base_sha": head,
        "stack_dir": "network",
        "session_id": "session-a",
        "diff_ref": ref,
        "diff_sha256": hashlib.sha256(patch.encode("utf-8")).hexdigest(),
        "feature_branch": None,  # this claim passed no feature branch name
        "workspace_mode": "isolated",
    }
    assert git(source, "rev-parse", "HEAD") == head
    assert git(source, "status", "--porcelain") == ""
    assert workspaces.list_request_folders() == []


def test_change_outside_the_stack_is_refused(tmp_path: Path, source: Path) -> None:
    workspaces, _, clone = claimed(tmp_path, source)
    (clone / "shared.txt").write_bytes(b"changed\n")

    with pytest.raises(WorkspaceError, match="outside the stack directory"):
        workspaces.collect_diff(REQUEST)


def test_move_into_the_stack_from_outside_is_refused(tmp_path: Path, source: Path) -> None:
    workspaces, _, clone = claimed(tmp_path, source)
    (clone / "shared.txt").rename(clone / "network" / "shared.txt")

    with pytest.raises(WorkspaceError, match="outside the stack directory"):
        workspaces.collect_diff(REQUEST)


def test_commit_in_the_clone_does_not_hide_the_change(tmp_path: Path, source: Path) -> None:
    """The diff is the clone's files against the bound base; the clone's own history is never read."""
    workspaces, _, clone = claimed(tmp_path, source)
    (clone / "network" / "notes.txt").write_bytes(b"two\n")
    git(clone, "commit", "-q", "-am", "ignored")

    files, patch = workspaces.collect_diff(REQUEST)

    assert files == ("network/notes.txt",)
    assert "+two" in patch
    assert git(source, "rev-list", "--count", "HEAD") == "1"


def test_a_later_submission_never_overwrites_the_stored_diff(tmp_path: Path, source: Path) -> None:
    workspaces, _, clone = claimed(tmp_path, source)
    (clone / "network" / "notes.txt").write_bytes(b"two\n")
    first = workspaces.collect_diff(REQUEST)[1]
    first_ref = workspaces.save_diff(REQUEST, first)
    (clone / "network" / "notes.txt").write_bytes(b"three\n")
    second = workspaces.collect_diff(REQUEST)[1]

    second_ref = workspaces.save_diff(REQUEST, second)

    assert first_ref == f"_diffs/{REQUEST}.patch"
    assert second_ref != first_ref
    assert (workspaces.root / first_ref).read_bytes() == first.encode("utf-8")
    assert (workspaces.root / second_ref).read_bytes() == second.encode("utf-8")
    assert workspaces.save_diff(REQUEST, first) == first_ref


def test_another_session_cannot_submit_the_workspace(tmp_path: Path, source: Path) -> None:
    workspaces, resolver, clone = claimed(tmp_path, source)
    (clone / "network" / "notes.txt").write_bytes(b"two\n")
    resolver.value = replace(resolver.value, session_id="session-b")

    with pytest.raises(WorkspaceError, match="another agent session"):
        workspaces.collect_diff(REQUEST)


def test_missing_binding_is_refused(tmp_path: Path, source: Path) -> None:
    workspaces, _, _ = claimed(tmp_path, source)
    (tmp_path / "work-platform" / "bindings" / f"{REQUEST}.json").unlink()

    with pytest.raises(WorkspaceError, match="no binding"):
        workspaces.collect_diff(REQUEST)


def test_missing_stack_folder_refuses_the_claim_and_leaves_no_clone(tmp_path: Path, source: Path) -> None:
    resolver = Resolver(source)
    resolver.value = replace(resolver.value, stack_dir="absent")
    workspaces = Workspaces(tmp_path / "work", None, resolver)

    with pytest.raises(WorkspaceError, match="stack directory"):
        workspaces.create(REQUEST)

    assert workspaces.list_request_folders() == []


def test_crlf_file_patch_still_applies(tmp_path: Path) -> None:
    """A CRLF blob must stay CRLF in the collected patch, so git apply can replay the change."""
    repo = tmp_path / "source"
    repo.mkdir()
    (repo / "main.tf").write_bytes(b"# MOCK source\r\nterraform {}\r\n")
    git(repo, "init", "-q", "-b", "main")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    workspaces = Workspaces(tmp_path / "work", source_repo=str(repo))
    clone = workspaces.root / workspaces.create(REQUEST)
    (clone / "main.tf").write_bytes(b"# MOCK source\r\nterraform {}\r\n# added\r\n")

    files, patch = workspaces.collect_diff(REQUEST)
    workspaces.save_diff(REQUEST, patch)

    assert files == ("main.tf",)
    assert "\r\n" in patch
    apply_root = tmp_path / "apply"
    git(tmp_path, "clone", "--quiet", "--", str(repo), str(apply_root))
    patch_file = tmp_path / "change.patch"
    patch_file.write_bytes(patch.encode("utf-8"))
    applied = subprocess.run(  # noqa: S603 - test helper, list arguments, no shell
        ["git", "-c", "core.autocrlf=false", "apply", "--check", "--binary", str(patch_file)],  # noqa: S607
        cwd=apply_root,
        capture_output=True,
        check=False,
    )
    assert applied.returncode == 0, applied.stderr.decode("utf-8", "replace")
    assert git(repo, "rev-list", "--count", "HEAD") == "1"  # submit never commits the source
    assert git(clone, "rev-list", "--count", "HEAD") == "1"  # collect_diff never commits the clone
