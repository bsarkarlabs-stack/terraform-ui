"""Release blocker: nothing the agent writes in its clone may run a program in the API process.

Each vector plants a harmless script that only creates a marker file. The submit must leave no marker.
The first test proves the script and marker work, so the others cannot pass vacuously.
"""

from __future__ import annotations

import os
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from app.services import workspace
from app.services.workspace import WorkspaceError, Workspaces

REQUEST = "req-0101"
pytestmark = pytest.mark.skipif(os.name == "nt", reason="the marker scripts need a POSIX shell")


def git(cwd: Path, *args: str) -> str:
    identity = ["-c", "user.name=t", "-c", "user.email=t@sbe.invalid"]
    done = subprocess.run(["git", *identity, *args], cwd=cwd, capture_output=True, check=True)  # noqa: S603, S607
    return done.stdout.decode("utf-8")


@pytest.fixture
def source(tmp_path: Path) -> Path:
    repo = tmp_path / "source"
    repo.mkdir()
    (repo / "notes.txt").write_bytes(b"one\n")
    git(repo, "init", "-q", "-b", "main")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    return repo


def script(tmp_path: Path, name: str) -> tuple[Path, Path]:
    marker = tmp_path / f"marker-{name}"
    file = tmp_path / f"{name}.sh"
    file.write_text(f"#!/bin/sh\ntouch '{marker}'\ncat \"$@\" 2>/dev/null || true\n", encoding="utf-8")
    file.chmod(0o755)
    return file, marker


def fsmonitor(clone: Path, run: Path) -> None:
    git(clone, "config", "core.fsmonitor", str(run))


def clean_filter(clone: Path, run: Path) -> None:
    git(clone, "config", "filter.x.clean", str(run))
    (clone / ".gitattributes").write_bytes(b"*.txt filter=x\n")


def external_diff(clone: Path, run: Path) -> None:
    git(clone, "config", "diff.external", str(run))


def textconv(clone: Path, run: Path) -> None:
    git(clone, "config", "diff.x.textconv", str(run))
    (clone / ".gitattributes").write_bytes(b"*.txt diff=x\n")


def index_hook(clone: Path, run: Path) -> None:
    hook = clone / ".git" / "hooks" / "post-index-change"
    hook.parent.mkdir(exist_ok=True)
    hook.write_bytes(run.read_bytes())
    hook.chmod(0o755)


VECTORS: dict[str, Callable[[Path, Path], None]] = {
    "fsmonitor": fsmonitor,
    "clean-filter": clean_filter,
    "diff-external": external_diff,
    "textconv": textconv,
    "post-index-change": index_hook,
}


def claim(tmp_path: Path, source: Path) -> tuple[Workspaces, Path]:
    workspaces = Workspaces(tmp_path / "work", str(source))
    clone = workspaces.root / workspaces.create(REQUEST)
    (clone / "notes.txt").write_bytes(b"two\n")
    return workspaces, clone


@pytest.mark.parametrize("vector", sorted(VECTORS))
def test_the_planted_program_runs_under_plain_git(vector: str, tmp_path: Path, source: Path) -> None:
    _, clone = claim(tmp_path, source)
    run, marker = script(tmp_path, vector)
    VECTORS[vector](clone, run)

    git(clone, "status")
    git(clone, "add", "-A")
    subprocess.run(["git", "diff", "--cached"], cwd=clone, capture_output=True, check=False)  # noqa: S603, S607

    assert marker.exists()


@pytest.mark.parametrize("vector", sorted(VECTORS))
def test_submit_runs_nothing_from_the_clone(vector: str, tmp_path: Path, source: Path) -> None:
    workspaces, clone = claim(tmp_path, source)
    run, marker = script(tmp_path, vector)
    VECTORS[vector](clone, run)
    marker.unlink(missing_ok=True)

    files, patch = workspaces.collect_diff(REQUEST)
    workspaces.save_diff(REQUEST, patch)

    assert "notes.txt" in files
    assert "+two" in patch
    assert not marker.exists()


def test_git_gets_no_secret_from_the_environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SBE_MCP_TOKEN", "not-a-real-token")
    monkeypatch.setenv("DATABASE_URL", "not-a-real-url")

    assert not {"SBE_MCP_TOKEN", "DATABASE_URL"} & set(workspace._git_env())


def test_nested_repository_is_refused(tmp_path: Path, source: Path) -> None:
    workspaces, clone = claim(tmp_path, source)
    (clone / "inner").mkdir()
    git(clone / "inner", "init", "-q")

    with pytest.raises(WorkspaceError, match="nested Git repository"):
        workspaces.collect_diff(REQUEST)


def test_link_in_place_of_the_clone_is_refused(tmp_path: Path, source: Path) -> None:
    workspaces, clone = claim(tmp_path, source)
    clone.rename(tmp_path / "moved")
    clone.symlink_to(tmp_path, target_is_directory=True)

    with pytest.raises(WorkspaceError, match="is a link"):
        workspaces.collect_diff(REQUEST)


def test_planted_link_under_the_diff_name_is_not_written_through(tmp_path: Path, source: Path) -> None:
    workspaces, _ = claim(tmp_path, source)
    patch = workspaces.collect_diff(REQUEST)[1]
    victim = tmp_path / "victim"
    victim.write_bytes(b"keep\n")
    (workspaces.root / "_diffs").mkdir(exist_ok=True)
    (workspaces.root / "_diffs" / f"{REQUEST}.patch").symlink_to(victim)

    workspaces.save_diff(REQUEST, patch)

    assert victim.read_bytes() == b"keep\n"
