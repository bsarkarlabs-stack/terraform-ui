"""Source overview for the wizard: a branch's own commits, stacks and modules, read from git only. Local temp repos."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from app.services.source_overview import OverviewError, overview


def git(cwd: Path, *args: str) -> str:
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid"}
    env.update({"GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"})
    # Test-only helper: fixed git arguments in a temporary repository.
    result = subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True, env=env)  # noqa: S603,S607
    return result.stdout.strip()


STACK = (
    'terraform {\n  required_providers {\n    aws = { source = "hashicorp/aws" }\n  }\n}\n'
    'module "net" {\n  source = "../../modules/network"\n}\n'
)
MODULE = 'resource "aws_vpc" "main" {\n  cidr_block = "10.0.0.0/16"\n}\n'


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "dummy-tf"
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    (root / "modules" / "network").mkdir(parents=True)
    (root / "modules" / "network" / "main.tf").write_text(MODULE, encoding="utf-8")
    (root / "envs" / "prod").mkdir(parents=True)
    (root / "envs" / "prod" / "main.tf").write_text(STACK, encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "prod stack")
    git(root, "checkout", "-q", "-b", "dev")
    (root / "envs" / "dev").mkdir(parents=True)
    (root / "envs" / "dev" / "main.tf").write_text(STACK, encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "add dev stack")
    git(root, "checkout", "-q", "main")
    return root


def test_lists_branches_and_reads_a_branch_not_the_checkout(repo: Path) -> None:
    result = overview(repo, "dev")

    assert result["branches"] == ["dev", "main"]
    assert result["branch"] == "dev"
    assert result["stacks"] == ["envs/dev", "envs/prod"]  # the dev stack exists only on dev
    assert result["modules"] == ["modules/network"]
    assert result["commits"][0]["subject"] == "add dev stack"
    assert len(result["commits"][0]["sha"]) == 10
    assert {row["path"] for row in result["last_change"]} == {"envs/dev/main.tf"}
    assert git(repo, "rev-parse", "--abbrev-ref", "HEAD") == "main"  # the checkout is untouched


def test_uncommitted_files_in_the_checkout_are_not_part_of_the_overview(repo: Path) -> None:
    (repo / "envs" / "scratch").mkdir(parents=True)
    (repo / "envs" / "scratch" / "main.tf").write_text(STACK, encoding="utf-8")

    result = overview(repo, "main")

    assert "envs/scratch" not in result["stacks"]
    assert (repo / "envs" / "scratch" / "main.tf").exists()


def test_a_branch_that_does_not_exist_or_an_option_like_name_is_refused(repo: Path) -> None:
    with pytest.raises(OverviewError) as missing:
        overview(repo, "release-9")
    assert missing.value.reason == "unknown_branch"
    with pytest.raises(OverviewError):
        overview(repo, "--upload-pack=evil")


def test_the_output_never_contains_the_source_path(repo: Path) -> None:
    result = overview(repo, None)
    assert str(repo) not in repr(result)
    assert result["branch"] == "dev" or result["branch"] == "main"
