"""Guard tests for the acceptance stack's mount check (TEST-ONLY). No Docker, no stack: docker is replaced by fakes.

The API container must mount this worktree's work/. A run started against a stack that mounts another worktree
must refuse before any test writes a workspace file. The Terraform source mount is not checked (the owner provides
it later).
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from tests.e2e import stack


def _mounts(work: Path) -> list[dict[str, str]]:
    return [{"Source": str(work), "Destination": stack.API_WORK_DEST}]


def test_matching_mounts_report_no_problem(tmp_path: Path) -> None:
    work = tmp_path / "work"
    expected = {stack.API_WORK_DEST: work}

    assert stack.mount_mismatches(_mounts(work), expected) == []


def test_work_mount_from_another_worktree_is_reported(tmp_path: Path) -> None:
    this_tree, other_tree = tmp_path / "this", tmp_path / "other"
    expected = stack.expected_api_mounts(work=this_tree / "work")

    problems = stack.mount_mismatches(_mounts(other_tree / "work"), expected)

    assert len(problems) == 1
    assert stack.API_WORK_DEST in problems[0]
    assert str(other_tree / "work") in problems[0]
    assert str(this_tree / "work") in problems[0]


def test_missing_mount_is_reported(tmp_path: Path) -> None:
    expected = {stack.API_WORK_DEST: tmp_path / "work"}

    problems = stack.mount_mismatches([], expected)

    assert problems == [f"{stack.API_WORK_DEST} is not mounted (expected {tmp_path / 'work'})"]


@pytest.mark.skipif(os.name != "nt", reason="Windows paths are compared case-insensitively")
def test_windows_paths_compare_case_insensitively(tmp_path: Path) -> None:
    expected = {stack.API_WORK_DEST: tmp_path / "work"}
    upper = [{"Source": str(tmp_path / "work").upper(), "Destination": stack.API_WORK_DEST}]

    assert stack.mount_mismatches(upper, expected) == []


def test_work_dir_override_is_the_expected_work_mount(tmp_path: Path) -> None:
    override = tmp_path / "elsewhere"

    expected = stack.expected_api_mounts(work=override)

    assert expected == {stack.API_WORK_DEST: override}


def test_check_refuses_when_the_api_mounts_another_worktree(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    other = tmp_path / "other-worktree"
    monkeypatch.setattr(stack, "api_container_mounts", lambda: _mounts(other / "work"))

    with pytest.raises(SystemExit, match="do not match this worktree"):
        stack.check_api_mounts()


def test_check_passes_when_the_api_mounts_this_worktree(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(stack, "api_container_mounts", lambda: _mounts(stack.REPO_ROOT / "work"))

    stack.check_api_mounts()


def test_no_running_api_container_refuses_without_inspecting(monkeypatch: pytest.MonkeyPatch) -> None:
    class Done:
        returncode = 0
        stdout = b""
        stderr = b""

    inspected: list[object] = []
    monkeypatch.setattr(stack, "compose", lambda args, **kwargs: Done())
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: inspected.append((a, k)))

    with pytest.raises(SystemExit, match="not running"):
        stack.api_container_mounts()
    assert inspected == []
