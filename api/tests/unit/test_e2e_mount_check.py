"""Guard tests for the acceptance stack's mount check (TEST-ONLY). No Docker, no stack: docker is replaced by fakes.

The API container must mount this worktree's work-e2e/ and .mock-source/. A run started against a stack that mounts
another worktree must refuse before any test writes a workspace file.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from tests.e2e import stack


def _mounts(work: Path, source: Path) -> list[dict[str, str]]:
    return [
        {"Source": str(work), "Destination": stack.API_WORK_DEST},
        {"Source": str(source), "Destination": stack.API_SOURCE_DEST},
    ]


def test_matching_mounts_report_no_problem(tmp_path: Path) -> None:
    work, source = tmp_path / "work", tmp_path / ".mock-source"
    expected = {stack.API_WORK_DEST: work, stack.API_SOURCE_DEST: source}

    assert stack.mount_mismatches(_mounts(work, source), expected) == []


def test_work_mount_from_another_worktree_is_reported(tmp_path: Path) -> None:
    this_tree, other_tree = tmp_path / "this", tmp_path / "other"
    expected = stack.expected_api_mounts(work=this_tree / "work")
    expected[stack.API_SOURCE_DEST] = this_tree / ".mock-source"

    problems = stack.mount_mismatches(_mounts(other_tree / "work", this_tree / ".mock-source"), expected)

    assert len(problems) == 1
    assert stack.API_WORK_DEST in problems[0]
    assert str(other_tree / "work") in problems[0]
    assert str(this_tree / "work") in problems[0]


def test_missing_mount_is_reported(tmp_path: Path) -> None:
    expected = {stack.API_WORK_DEST: tmp_path / "work", stack.API_SOURCE_DEST: tmp_path / ".mock-source"}
    only_work = [{"Source": str(tmp_path / "work"), "Destination": stack.API_WORK_DEST}]

    problems = stack.mount_mismatches(only_work, expected)

    assert problems == [f"{stack.API_SOURCE_DEST} is not mounted (expected {tmp_path / '.mock-source'})"]


@pytest.mark.skipif(os.name != "nt", reason="Windows paths are compared case-insensitively")
def test_windows_paths_compare_case_insensitively(tmp_path: Path) -> None:
    expected = {stack.API_WORK_DEST: tmp_path / "work"}
    upper = [{"Source": str(tmp_path / "work").upper(), "Destination": stack.API_WORK_DEST}]

    assert stack.mount_mismatches(upper, expected) == []


# Docker Desktop reports D:\repos\terraform-ui as /run/desktop/mnt/host/d/repos/terraform-ui. Fixed paths, so these
# cases run on every platform.
THIS_TREE = r"D:\repos\terraform-ui"
DESKTOP_TREE = "/run/desktop/mnt/host/d/repos/terraform-ui"
WINDOWS_EXPECTED = {
    stack.API_WORK_DEST: Path(THIS_TREE + r"\work-e2e"),
    stack.API_SOURCE_DEST: Path(THIS_TREE + r"\.mock-source"),
}


def _sources(work: str, source: str) -> list[dict[str, str]]:
    return [
        {"Source": work, "Destination": stack.API_WORK_DEST},
        {"Source": source, "Destination": stack.API_SOURCE_DEST},
    ]


def test_docker_desktop_form_of_this_worktree_is_accepted() -> None:
    mounts = _sources(f"{DESKTOP_TREE}/work-e2e", f"{DESKTOP_TREE}/.mock-source")

    assert stack.mount_mismatches(mounts, WINDOWS_EXPECTED) == []


def test_plain_windows_form_of_this_worktree_is_accepted() -> None:
    mounts = _sources(THIS_TREE + r"\work-e2e", THIS_TREE + r"\.mock-source")

    assert stack.mount_mismatches(mounts, WINDOWS_EXPECTED) == []


@pytest.mark.parametrize(
    "work",
    [
        pytest.param("/run/desktop/mnt/host/d/repos/terraform-ui-2/work-e2e", id="another-worktree"),
        pytest.param("/run/desktop/mnt/host/c/repos/terraform-ui/work-e2e", id="another-drive"),
        pytest.param(f"{DESKTOP_TREE}/work", id="work-instead-of-work-e2e"),
        pytest.param(DESKTOP_TREE, id="parent"),
        pytest.param(f"{DESKTOP_TREE}/work-e2e/child", id="child"),
        pytest.param(f"{DESKTOP_TREE}/work-e2e-old", id="longer-name"),
        pytest.param(f"{DESKTOP_TREE}/work-e2", id="shorter-name"),
        pytest.param("/run/desktop/mnt/host/d", id="drive-root"),
        pytest.param("/run/desktop/mnt/host/wsl/d/repos/terraform-ui/work-e2e", id="not-a-drive-letter"),
        pytest.param(f"/other{DESKTOP_TREE}/work-e2e", id="prefix-not-at-the-start"),
        pytest.param("/mnt/d/repos/terraform-ui/work-e2e", id="form-not-reported-by-docker-desktop"),
    ],
)
def test_docker_desktop_form_of_any_other_folder_is_refused(work: str) -> None:
    problems = stack.mount_mismatches(_sources(work, f"{DESKTOP_TREE}/.mock-source"), WINDOWS_EXPECTED)

    assert len(problems) == 1
    assert f"{stack.API_WORK_DEST} is mounted from {work}," in problems[0]


def test_missing_mount_is_refused_next_to_a_docker_desktop_mount() -> None:
    only_source = _sources("", f"{DESKTOP_TREE}/.mock-source")[1:]

    problems = stack.mount_mismatches(only_source, WINDOWS_EXPECTED)

    assert problems == [
        f"{stack.API_WORK_DEST} is not mounted (expected {WINDOWS_EXPECTED[stack.API_WORK_DEST]})",
    ]


def test_check_refuses_the_docker_desktop_form_of_another_worktree(monkeypatch: pytest.MonkeyPatch) -> None:
    other = "/run/desktop/mnt/host/d/repos/other-worktree"
    monkeypatch.setattr(stack, "expected_api_mounts", lambda work=None: WINDOWS_EXPECTED)
    monkeypatch.setattr(stack, "api_container_mounts", lambda: _sources(f"{other}/work-e2e", f"{other}/.mock-source"))

    with pytest.raises(SystemExit, match="do not match this worktree"):
        stack.check_api_mounts()


def test_work_dir_override_is_the_expected_work_mount(tmp_path: Path) -> None:
    override = tmp_path / "elsewhere"

    expected = stack.expected_api_mounts(work=override)

    assert expected[stack.API_WORK_DEST] == override
    assert expected[stack.API_SOURCE_DEST] == stack.REPO_ROOT / ".mock-source"


def test_default_expected_work_mount_is_the_e2e_folder() -> None:
    expected = stack.expected_api_mounts()

    assert expected[stack.API_WORK_DEST] == stack.REPO_ROOT / "work-e2e"
    assert expected[stack.API_WORK_DEST] != stack.REPO_ROOT / "work"


def test_check_refuses_when_the_api_mounts_another_worktree(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    this_tree = stack.REPO_ROOT
    other = tmp_path / "other-worktree"
    monkeypatch.setattr(stack, "api_container_mounts", lambda: _mounts(other / "work", this_tree / ".mock-source"))

    with pytest.raises(SystemExit, match="do not match this worktree"):
        stack.check_api_mounts()


def test_check_passes_when_the_api_mounts_this_worktree(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        stack, "api_container_mounts", lambda: _mounts(stack.REPO_ROOT / "work-e2e", stack.REPO_ROOT / ".mock-source")
    )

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
