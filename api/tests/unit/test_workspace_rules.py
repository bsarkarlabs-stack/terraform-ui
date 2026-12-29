"""Path and input rules for workspaces (T2-07, T-2.3). No git is run here."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.services.workspace import WorkspaceError, Workspaces, _check_relative


@pytest.mark.parametrize(
    "name",
    ["../outside.tf", "a/../../outside.tf", "/etc/passwd", "\\windows\\system32", "C:/secrets.tf", ".git/config"],
)
def test_changed_file_outside_the_clone_is_refused(name: str) -> None:
    with pytest.raises(WorkspaceError):
        _check_relative(name)


@pytest.mark.parametrize("name", ["main.tf", "modules/subnet/main.tf", "variables.tf"])
def test_plain_relative_changed_files_are_allowed(tmp_path: Path, name: str) -> None:
    assert _check_relative(name) is None  # accepted: no WorkspaceError is raised
    clone = tmp_path / "clone"
    assert (clone / name).resolve().is_relative_to(clone.resolve())  # the file lands inside the clone


@pytest.mark.parametrize("request_id", ["../x", "req-../../x", "req-", "REQ-0001", "_diffs", "req-a/b", ""])
def test_request_id_must_match_the_strict_pattern(tmp_path: Path, request_id: str) -> None:
    workspaces = Workspaces(tmp_path / "work", source_repo="unused")
    with pytest.raises(WorkspaceError):
        workspaces.path_for(request_id)


def test_valid_request_id_maps_inside_the_root(tmp_path: Path) -> None:
    root = tmp_path / "work"
    path = Workspaces(root, source_repo=None).path_for("req-0101")
    assert path.parent == root


def test_create_without_source_is_refused_and_leaves_no_folder(tmp_path: Path) -> None:
    workspaces = Workspaces(tmp_path / "work", source_repo=None)
    with pytest.raises(WorkspaceError, match="not configured"):
        workspaces.create("req-0101")
    assert not (tmp_path / "work" / "req-0101").exists()


def test_source_that_looks_like_a_git_option_is_refused(tmp_path: Path) -> None:
    workspaces = Workspaces(tmp_path / "work", source_repo="--upload-pack=evil")
    with pytest.raises(WorkspaceError):
        workspaces.create("req-0101")


def test_remove_of_missing_workspace_is_quiet(tmp_path: Path) -> None:
    root = tmp_path / "work"
    result = Workspaces(root, source_repo=None).remove("req-0101")  # must not raise
    assert result is None
    assert not (root / "req-0101").exists()  # nothing is created by the remove
