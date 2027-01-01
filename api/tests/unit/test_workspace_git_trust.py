"""Per-claim git trust: only the claim's canonical source is trusted, in a temporary config that is always removed.

The ownership check itself is a Linux container behaviour (a root-owned mount read by the non-root API user), so it is
verified in the container run. These tests cover the host-side rules: which paths are trusted, how the temporary
config is written, that it is deleted on success and on error, and that nothing trusted leaks out of the block.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from app.integrations import git_trust
from app.services import workspace as ws


def _git(cwd: Path, *args: str) -> None:
    # Test fixture only: fixed arguments, no shell.
    subprocess.run(["git", "-c", "init.defaultBranch=main", *args], cwd=cwd, check=True, capture_output=True)  # noqa: S603, S607


@pytest.fixture
def source(tmp_path: Path) -> Path:
    repo = tmp_path / "source"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "t@example.invalid")
    _git(repo, "config", "user.name", "t")
    (repo / "main.tf").write_text("# fixture\n", encoding="utf-8")
    _git(repo, "add", "main.tf")
    _git(repo, "commit", "-q", "-m", "init")
    return repo


def test_a_real_repository_trusts_exactly_its_work_tree_and_git_folder(source: Path) -> None:
    root, git_dir = ws.canonical_trusted_paths(source)
    assert root == source.resolve().as_posix()
    assert git_dir == (source.resolve() / ".git").as_posix()


def test_a_missing_folder_trusts_nothing(tmp_path: Path) -> None:
    assert ws.canonical_trusted_paths(tmp_path / "nope") == ()


def test_a_folder_without_git_trusts_nothing(tmp_path: Path) -> None:
    plain = tmp_path / "plain"
    plain.mkdir()
    assert ws.canonical_trusted_paths(plain) == ()


def test_a_symlinked_git_folder_trusts_nothing(source: Path, tmp_path: Path) -> None:
    elsewhere = tmp_path / "elsewhere-git"
    elsewhere.mkdir()
    link_source = tmp_path / "linked-source"
    link_source.mkdir()
    (link_source / "main.tf").write_text("# x\n", encoding="utf-8")
    try:
        os.symlink(elsewhere, link_source / ".git", target_is_directory=True)
    except OSError:
        pytest.skip("creating symlinks needs a privilege this host does not grant")
    assert ws.canonical_trusted_paths(link_source) == ()


def test_a_symlinked_source_folder_trusts_nothing(source: Path, tmp_path: Path) -> None:
    link = tmp_path / "source-link"
    try:
        os.symlink(source, link, target_is_directory=True)
    except OSError:
        pytest.skip("creating symlinks needs a privilege this host does not grant")
    assert ws.canonical_trusted_paths(link) == ()


def test_a_path_with_a_quote_or_backslash_is_not_written_into_config(tmp_path: Path) -> None:
    for char in ('"', "\\", "\n", "\t"):
        assert char in git_trust._UNSAFE_CONFIG_CHARS
    odd = tmp_path / 'bad"name'
    try:
        odd.mkdir()
    except OSError:
        pytest.skip("this filesystem cannot hold a quote in a folder name; the character rule is checked above")
    assert ws.canonical_trusted_paths(odd) == ()


def test_the_temporary_config_holds_only_the_trusted_paths_and_is_deleted(source: Path, tmp_path: Path) -> None:
    state = tmp_path / "state"
    trusted = ws.canonical_trusted_paths(source)
    seen: dict[str, str] = {}
    with ws.claim_git_config(state, trusted):
        name = ws._GIT_CONFIG_FILE.get()
        assert name is not None
        assert os.environ.get("X") is None  # the block does not change the process environment
        seen["text"] = Path(name).read_text(encoding="utf-8")
        seen["mode_path"] = name
        assert ws._git_env()["GIT_CONFIG_GLOBAL"] == name
    assert ws._GIT_CONFIG_FILE.get() is None
    assert ws._git_env()["GIT_CONFIG_GLOBAL"] == os.devnull
    assert not Path(seen["mode_path"]).exists()
    for path in trusted:
        assert f"directory = {path}" in seen["text"]
    assert seen["text"].count("[safe]") == len(trusted)
    assert "*" not in seen["text"]


def test_the_temporary_config_is_deleted_even_when_the_block_fails(source: Path, tmp_path: Path) -> None:
    state = tmp_path / "state"
    recorded: list[str] = []
    with pytest.raises(RuntimeError), ws.claim_git_config(state, ws.canonical_trusted_paths(source)):
        recorded.append(ws._GIT_CONFIG_FILE.get() or "")
        raise RuntimeError("claim failed")
    assert recorded and not Path(recorded[0]).exists()
    assert ws._GIT_CONFIG_FILE.get() is None


def test_an_empty_trust_set_leaves_git_with_no_trusted_paths(tmp_path: Path) -> None:
    with ws.claim_git_config(tmp_path / "state", ()):
        assert ws._GIT_CONFIG_FILE.get() is None
        assert ws._git_env()["GIT_CONFIG_GLOBAL"] == os.devnull


def test_two_claims_get_separate_files(source: Path, tmp_path: Path) -> None:
    state = tmp_path / "state"
    trusted = ws.canonical_trusted_paths(source)
    with ws.claim_git_config(state, trusted):
        first = ws._GIT_CONFIG_FILE.get()
        with ws.claim_git_config(state, trusted):
            second = ws._GIT_CONFIG_FILE.get()
            assert second != first
        assert ws._GIT_CONFIG_FILE.get() == first
        assert Path(first or "").exists()
    assert not Path(first or "").exists()


def test_a_clone_inside_the_block_reads_the_trusted_source(source: Path, tmp_path: Path) -> None:
    out = tmp_path / "clone"
    with ws.claim_git_config(tmp_path / "state", ws.canonical_trusted_paths(source)):
        ws._run_git(["clone", "--quiet", "--no-local", "--", str(source), str(out)])
    assert (out / "main.tf").read_text(encoding="utf-8") == "# fixture\n"
