"""E.13 workspace path mapping and repository reference (T-E13-01, T-E13-02, T-E13-03).

Pure rules are checked without git. T-E13-03 uses a real local git repository in tmp_path (no remote, no network).
No AWS, no account ids: every path here is a local temporary path.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from app.services import workspace_paths as wp
from app.services.workspace import WorkspaceError, Workspaces
from app.services.workspace_paths import WorkspacePathError

# --- T-E13-01: the returned host path is inside work/ ------------------------------------------------------------


def test_T_E13_01_claim_location_is_work_relative(tmp_path: Path) -> None:
    location = wp.workspace_location("req-0101", host_root=None)
    assert location.workspace == "req-0101"
    assert location.host_relative_path == "work/req-0101"
    assert location.host_path is None  # SBE_WORKSPACE_HOST_ROOT not set: only the relative path is shown


def test_T_E13_01_host_path_is_built_from_the_host_root_and_stays_inside_work(tmp_path: Path) -> None:
    host_root = r"D:\github\terraform-ui\work"
    location = wp.workspace_location("req-0101", host_root=host_root)
    assert location.host_path == r"D:\github\terraform-ui\work\req-0101"
    assert location.host_path.startswith(host_root + "\\")


def test_T_E13_01_posix_host_root_is_supported() -> None:
    assert wp.host_path("req-0101", "/srv/sbe/work") == "/srv/sbe/work/req-0101"


def test_T_E13_01_container_path_never_appears_in_the_location(tmp_path: Path) -> None:
    container_root = tmp_path / "container-work"
    container_root.mkdir()
    location = wp.workspace_location("req-0101", host_root=None)
    assert str(container_root) not in location.host_relative_path
    assert not Path(location.host_relative_path).is_absolute()


def test_T_E13_01_resolved_workspace_sits_directly_under_the_root(tmp_path: Path) -> None:
    work_root = tmp_path / "work"
    work_root.mkdir()
    path = wp.resolve_inside_root(work_root, "req-0101")
    assert path.parent.resolve() == work_root.resolve()


def test_host_root_from_env_is_optional() -> None:
    assert wp.host_root_from_env({}) is None
    assert wp.host_root_from_env({wp.HOST_ROOT_ENV: "   "}) is None
    assert wp.host_root_from_env({wp.HOST_ROOT_ENV: r"C:\sbe\work"}) == r"C:\sbe\work"


# --- T-E13-02: traversal names are refused -----------------------------------------------------------------------


@pytest.mark.parametrize(
    "name",
    [
        "../outside",
        "req-../../outside",
        "req-0101/../../etc",
        "..",
        ".",
        "req-0101/..",
        "/etc/passwd",
        "\\\\server\\share",
        "C:req-0101",
        "C:\\Windows",
        "req-a/b",
        "req-a\\b",
        "_diffs",
        "",
        "REQ-0101",
        "req-",
    ],
)
def test_T_E13_02_traversal_or_absolute_name_is_refused(name: str) -> None:
    with pytest.raises(WorkspacePathError):
        wp.host_relative_path(name)
    with pytest.raises(WorkspacePathError):
        wp.workspace_location(name, host_root=r"D:\sbe\work")


@pytest.mark.parametrize("host_root", ["relative\\work", "work", "C:\\sbe\\..\\etc", "/srv/../etc"])
def test_T_E13_02_host_root_must_be_absolute_and_without_dotdot(host_root: str) -> None:
    with pytest.raises(WorkspacePathError):
        wp.host_path("req-0101", host_root)


def test_T_E13_02_symlinked_workspace_is_refused(tmp_path: Path) -> None:
    work_root = tmp_path / "work"
    work_root.mkdir()
    target = tmp_path / "elsewhere"
    target.mkdir()
    link = work_root / "req-0101"
    try:
        os.symlink(target, link, target_is_directory=True)
    except OSError:  # Windows without developer mode or the symlink privilege: use a junction instead
        if os.name != "nt":
            pytest.skip("symlink creation not permitted on this host")
        command = ["cmd", "/c", "mklink", "/J", str(link), str(target)]  # fixed arguments, no shell, temp paths only
        done = subprocess.run(command, capture_output=True, text=True, check=False)  # noqa: S603, S607
        if done.returncode != 0:
            pytest.skip(f"neither symlink nor junction can be created on this host: {done.stderr.strip()}")
    with pytest.raises(WorkspacePathError):
        wp.resolve_inside_root(work_root, "req-0101")


# --- T-E13-03: the recorded base commit equals the snapshot commit -----------------------------------------------

GIT_ID = ["-c", "user.name=SBE Test", "-c", "user.email=test@example.invalid"]


def _git(cwd: Path, *args: str) -> str:
    done = subprocess.run(["git", *GIT_ID, *args], cwd=cwd, capture_output=True, text=True, check=True)  # noqa: S603, S607
    return done.stdout.strip()


@pytest.fixture
def source_repo(tmp_path: Path) -> Path:
    if shutil.which("git") is None:
        pytest.skip("git is not on PATH")
    repo = tmp_path / "source"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    (repo / "main.tf").write_text("terraform {}\n", encoding="utf-8")
    _git(repo, "add", "main.tf")
    _git(repo, "commit", "-q", "-m", "first")
    return repo


def test_T_E13_03_recorded_base_commit_equals_the_snapshot_commit(tmp_path: Path, source_repo: Path) -> None:
    snapshot_commit = _git(source_repo, "rev-parse", "HEAD")
    workspaces = Workspaces(tmp_path / "work", source_repo=str(source_repo))
    workspaces.create("req-0101")

    # The source moves on after the snapshot. The record must keep the commit that was snapshotted.
    (source_repo / "main.tf").write_text('terraform { required_version = ">= 1.6" }\n', encoding="utf-8")
    _git(source_repo, "commit", "-q", "-am", "second")
    assert _git(source_repo, "rev-parse", "HEAD") != snapshot_commit

    branch, commit = workspaces.base_snapshot("req-0101")
    reference = wp.repository_reference(str(source_repo), branch, commit)
    assert reference.base_commit_sha == snapshot_commit
    assert reference.base_ref == "main"
    assert reference.remote == str(source_repo)


def test_T_E13_03_base_snapshot_refuses_a_missing_workspace(tmp_path: Path) -> None:
    with pytest.raises(WorkspaceError):  # the folder was never created
        Workspaces(tmp_path / "work", source_repo=None).base_snapshot("req-0101")


# --- validators used when recording the reference -----------------------------------------------------------------


@pytest.mark.parametrize("sha", ["abc1234", "G" * 40, "A" * 40, "a" * 39, "a" * 41])
def test_commit_must_be_a_full_lowercase_id(sha: str) -> None:
    with pytest.raises(WorkspacePathError):
        wp.validate_commit_sha(sha)


def test_full_commit_ids_are_accepted() -> None:
    assert wp.validate_commit_sha("a" * 40) == "a" * 40
    assert wp.validate_commit_sha("b" * 64) == "b" * 64


@pytest.mark.parametrize("ref", ["", "-main", "main..x", "main/", "feat@{1}", "a\\b", "x" * 121, "--upload-pack=x"])
def test_base_ref_rules(ref: str) -> None:
    with pytest.raises(WorkspacePathError):
        wp.validate_base_ref(ref)


def test_detached_head_is_recorded_as_HEAD() -> None:
    assert wp.validate_base_ref("HEAD") == "HEAD"
    assert wp.validate_base_ref("release/2026.12") == "release/2026.12"


@pytest.mark.parametrize("remote", ["", "-upload-pack=x", "relative/repo", "https://example.invalid/acme.git"])
def test_remote_must_be_a_local_absolute_path(remote: str) -> None:
    with pytest.raises(WorkspacePathError):
        wp.repository_reference(remote, "main", "a" * 40)
