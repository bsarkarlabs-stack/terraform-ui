"""The claim checks out the request's feature branch in its own clone, and the base is recorded before the checkout.

Local git only. No remote, no network. The source is a temporary repository built here.
"""

from __future__ import annotations

import os
import subprocess
from datetime import date
from pathlib import Path

import pytest

from app.domain.branch_naming import feature_branch_name
from app.services.workspace import Workspaces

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


def test_claim_checks_out_the_feature_branch_and_keeps_the_base_recorded(tmp_path: Path, source: Path) -> None:
    head = git(source, "rev-parse", "HEAD")
    name = feature_branch_name(REQUEST, date(2027, 1, 1), "Add subnet")
    workspaces = Workspaces(tmp_path / "work", str(source), state_root=tmp_path / "state")

    folder = workspaces.create(REQUEST, feature_branch=name)

    clone = tmp_path / "work" / folder
    assert git(clone, "rev-parse", "--abbrev-ref", "HEAD") == name
    assert git(clone, "rev-parse", "HEAD") == head
    binding = workspaces.binding(REQUEST)
    assert binding is not None
    assert binding["base_branch"] == "main"
    assert binding["base_sha"] == head
    assert binding["feature_branch"] == name
    assert workspaces.feature_branch(REQUEST) == name
    # The source repository is untouched: no branch was created there.
    assert git(source, "branch", "--list", name) == ""


def test_claim_without_a_feature_branch_stays_on_the_base(tmp_path: Path, source: Path) -> None:
    workspaces = Workspaces(tmp_path / "work", str(source), state_root=tmp_path / "state")
    folder = workspaces.create(REQUEST)
    assert git(tmp_path / "work" / folder, "rev-parse", "--abbrev-ref", "HEAD") == "main"
    assert workspaces.feature_branch(REQUEST) is None
