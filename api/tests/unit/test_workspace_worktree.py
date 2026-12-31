"""Worktree mode: a git worktree of the linked source on the request's feature branch. Local git only.

The source is a temporary repository built here. The tests check that the source checkout is left as it was, that
uncommitted source files never reach the worktree, and that release leaves no registration behind.
"""

from __future__ import annotations

import os
import subprocess
from datetime import date
from pathlib import Path

import pytest

from app.domain.branch_naming import feature_branch_name
from app.domain.workspace_mode import ISOLATED, WORKTREE, is_valid_mode
from app.services.workspace import WorkspaceError, Workspaces
from app.services.workspace_binding import SourceBinding

REQUEST = "req-0a1b2c3d"


def git(cwd: Path, *args: str) -> str:
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid"}
    env.update({"GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"})
    # Test-only helper: fixed git arguments in a temporary repository.
    result = subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True, env=env)  # noqa: S603,S607
    return result.stdout.strip()


@pytest.fixture
def source(tmp_path: Path) -> Path:
    repo = tmp_path / "source"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    (repo / "network").mkdir()
    (repo / "network" / "main.tf").write_text("# network\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    return repo


def worktree_workspaces(tmp_path: Path, source: Path, stack: str = "network") -> Workspaces:
    def resolver(_code: str) -> SourceBinding:
        return SourceBinding(source, stack, None, WORKTREE)

    return Workspaces(tmp_path / "work", str(source), resolver=resolver, state_root=tmp_path / "state")


def branch_for(source: Path) -> str:
    return feature_branch_name(REQUEST, date(2027, 1, 1), "Add subnet")


def test_worktree_is_on_the_feature_branch_and_the_source_checkout_is_untouched(tmp_path: Path, source: Path) -> None:
    head = git(source, "rev-parse", "HEAD")
    name = branch_for(source)

    folder = worktree_workspaces(tmp_path, source).create(REQUEST, feature_branch=name)

    clone = tmp_path / "work" / folder
    assert git(clone, "rev-parse", "--abbrev-ref", "HEAD") == name
    assert git(clone, "rev-parse", "HEAD") == head
    assert git(source, "rev-parse", "--abbrev-ref", "HEAD") == "main"
    assert git(source, "rev-parse", "HEAD") == head
    assert git(source, "status", "--porcelain") == ""
    assert str(clone.resolve()) in git(source, "worktree", "list", "--porcelain").replace("\\", "/") or (
        clone.name in git(source, "worktree", "list", "--porcelain")
    )


def test_uncommitted_source_edits_never_reach_the_worktree(tmp_path: Path, source: Path) -> None:
    (source / "network" / "main.tf").write_text("# local edit, not committed\n", encoding="utf-8")
    (source / "scratch.txt").write_text("untracked\n", encoding="utf-8")

    folder = worktree_workspaces(tmp_path, source).create(REQUEST, feature_branch=branch_for(source))

    clone = tmp_path / "work" / folder
    assert (clone / "network" / "main.tf").read_text(encoding="utf-8") == "# network\n"
    assert not (clone / "scratch.txt").exists()
    # The source's own uncommitted work is still there, exactly as it was.
    assert (source / "network" / "main.tf").read_text(encoding="utf-8") == "# local edit, not committed\n"
    assert (source / "scratch.txt").exists()


def test_release_unregisters_the_worktree_and_keeps_the_source_clean(tmp_path: Path, source: Path) -> None:
    workspaces = worktree_workspaces(tmp_path, source)
    folder = workspaces.create(REQUEST, feature_branch=branch_for(source))

    workspaces.remove(REQUEST)

    assert not (tmp_path / "work" / folder).exists()
    listing = git(source, "worktree", "list", "--porcelain")
    assert listing.count("worktree ") == 1
    assert git(source, "status", "--porcelain") == ""


def test_a_retry_reuses_the_feature_branch_while_it_still_sits_at_the_base(tmp_path: Path, source: Path) -> None:
    name = branch_for(source)
    workspaces = worktree_workspaces(tmp_path, source)
    workspaces.create(REQUEST, feature_branch=name)

    folder = workspaces.create(REQUEST, feature_branch=name)  # a claim after a release

    assert git(tmp_path / "work" / folder, "rev-parse", "--abbrev-ref", "HEAD") == name


def test_a_feature_branch_with_other_commits_is_refused_not_reset(tmp_path: Path, source: Path) -> None:
    name = branch_for(source)
    git(source, "branch", name)
    git(source, "checkout", "-q", name)
    (source / "other.txt").write_text("someone's commit\n", encoding="utf-8")
    git(source, "add", "-A")
    git(source, "commit", "-q", "-m", "other work")
    git(source, "checkout", "-q", "main")
    other_tip = git(source, "rev-parse", name)

    with pytest.raises(WorkspaceError):
        worktree_workspaces(tmp_path, source).create(REQUEST, feature_branch=name)

    assert git(source, "rev-parse", name) == other_tip
    assert git(source, "rev-parse", "--abbrev-ref", "HEAD") == "main"


def test_a_detached_source_is_refused(tmp_path: Path, source: Path) -> None:
    git(source, "checkout", "-q", "--detach")

    with pytest.raises(WorkspaceError):
        worktree_workspaces(tmp_path, source).create(REQUEST, feature_branch=branch_for(source))


def test_worktree_mode_needs_a_feature_branch(tmp_path: Path, source: Path) -> None:
    with pytest.raises(WorkspaceError):
        worktree_workspaces(tmp_path, source).create(REQUEST, feature_branch=None)


def test_the_binding_records_the_base_and_the_mode(tmp_path: Path, source: Path) -> None:
    head = git(source, "rev-parse", "HEAD")
    workspaces = worktree_workspaces(tmp_path, source)
    workspaces.create(REQUEST, feature_branch=branch_for(source))

    data = workspaces.binding(REQUEST)

    assert data is not None
    assert data["workspace_mode"] == WORKTREE
    assert data["base_branch"] == "main"
    assert data["base_sha"] == head
    assert data["feature_branch"] == branch_for(source)


def test_modes_are_a_fixed_set() -> None:
    assert is_valid_mode(ISOLATED)
    assert is_valid_mode(WORKTREE)
    assert not is_valid_mode("direct")
    assert not is_valid_mode(None)


def selected_workspaces(tmp_path: Path, source: Path, branch: str, mode: str) -> Workspaces:
    """A claim whose dashboard-selected base branch is `branch`, in either workspace mode."""

    def resolver(_code: str) -> SourceBinding:
        return SourceBinding(source, ".", None, mode, branch)

    return Workspaces(tmp_path / "work", str(source), resolver=resolver, state_root=tmp_path / "state")


@pytest.mark.parametrize("mode", [ISOLATED, WORKTREE])
def test_the_selected_branch_is_the_base_even_when_another_branch_is_checked_out(
    tmp_path: Path, source: Path, mode: str
) -> None:
    main_head = git(source, "rev-parse", "HEAD")
    git(source, "checkout", "-q", "-b", "other")
    (source / "other.txt").write_text("checked out here\n", encoding="utf-8")
    git(source, "add", "-A")
    git(source, "commit", "-q", "-m", "other")
    other_head = git(source, "rev-parse", "HEAD")
    assert other_head != main_head

    name = branch_for(source)
    folder = selected_workspaces(tmp_path, source, "main", mode).create(REQUEST, feature_branch=name)

    clone = tmp_path / "work" / folder
    assert git(clone, "rev-parse", "HEAD") == main_head  # the selected base, not the checkout's HEAD
    assert not (clone / "other.txt").exists()
    data = selected_workspaces(tmp_path, source, "main", mode).binding(REQUEST)
    assert data is not None
    assert (data["base_branch"], data["base_sha"]) == ("main", main_head)
    assert git(source, "rev-parse", "--abbrev-ref", "HEAD") == "other"  # the checkout stays where it was


@pytest.mark.parametrize("mode", [ISOLATED, WORKTREE])
def test_a_selected_branch_that_does_not_exist_is_refused(tmp_path: Path, source: Path, mode: str) -> None:
    with pytest.raises(WorkspaceError):
        selected_workspaces(tmp_path, source, "release-9", mode).create(REQUEST, feature_branch=branch_for(source))


@pytest.mark.parametrize("mode", [ISOLATED, WORKTREE])
def test_a_retry_reuses_the_recorded_base_commit_after_the_branch_moves(
    tmp_path: Path, source: Path, mode: str
) -> None:
    first_head = git(source, "rev-parse", "HEAD")
    name = branch_for(source)
    selected_workspaces(tmp_path, source, "main", mode).create(REQUEST, feature_branch=name)
    selected_workspaces(tmp_path, source, "main", mode).remove(REQUEST)

    (source / "network" / "main.tf").write_text("# moved on\n", encoding="utf-8")
    git(source, "commit", "-q", "-am", "move main on")
    assert git(source, "rev-parse", "HEAD") != first_head

    folder = selected_workspaces(tmp_path, source, "main", mode).create(REQUEST, feature_branch=name)

    clone = tmp_path / "work" / folder
    assert git(clone, "rev-parse", "HEAD") == first_head
    assert git(clone, "rev-parse", "--abbrev-ref", "HEAD") == name
