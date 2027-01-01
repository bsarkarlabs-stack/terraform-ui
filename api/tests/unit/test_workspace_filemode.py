"""Submit must not treat Windows bind-mount execute bits as a real file-mode change.

On a filesystem that stores Unix modes, chmod 0755 is still staged as 100755 so F01 can refuse it.
"""

from __future__ import annotations

import os
import stat
import subprocess
from pathlib import Path

import pytest

from app.services.workspace import Workspaces

REQUEST = "req-0f11e001"


def _git(cwd: Path, *args: str) -> str:
    done = subprocess.run(  # noqa: S603 - test helper, list arguments, no shell
        ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid", *args],  # noqa: S607
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout


def _source(tmp_path: Path) -> Path:
    repo = tmp_path / "source"
    repo.mkdir()
    (repo / "main.tf").write_bytes(b"# mock source\n")
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "base")
    return repo


def _claimed(tmp_path: Path) -> tuple[Workspaces, Path]:
    workspaces = Workspaces(tmp_path / "work", str(_source(tmp_path)))
    clone = workspaces.root / workspaces.create(REQUEST)
    return workspaces, clone


def _honors_filemode(folder: Path) -> bool:
    probe = folder / ".mode-probe"
    probe.write_bytes(b"x")
    # Set an execute bit and read it back: a filesystem that cannot store Unix modes (Windows) drops it.
    probe.chmod(0o755)
    honored = probe.stat().st_mode & (stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH) != 0
    probe.unlink()
    return honored


def test_untrusted_execute_bits_keep_a_normal_tf_edit_at_100644(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Bind-mount case: every written file looks executable, but the change is still a normal .tf edit."""
    workspaces, clone = _claimed(tmp_path)
    (clone / "main.tf").write_bytes(b"# mock source\n# change\n")
    (clone / "marker.tf").write_bytes(b"# marker\n")
    os.chmod(clone / "main.tf", 0o777)  # noqa: S103 - bind-mount files appear world-writable and executable
    os.chmod(clone / "marker.tf", 0o777)  # noqa: S103 - bind-mount files appear world-writable and executable
    real_chmod = os.chmod

    def refuse_host_written(path: str | os.PathLike[str], mode: int, *args: object, **kwargs: object) -> None:
        if Path(path).name in {"main.tf", "marker.tf"}:
            raise PermissionError("chmod refused on a host-written bind-mount file")
        real_chmod(path, mode, *args, **kwargs)

    monkeypatch.setattr(os, "chmod", refuse_host_written)

    files, patch = workspaces.collect_diff(REQUEST)

    assert files == ("main.tf", "marker.tf")
    assert "100755" not in patch
    assert "new file mode 100644" in patch
    assert "+# change" in patch


def test_chmod_755_on_a_mode_honoring_worktree_is_still_staged_executable(tmp_path: Path) -> None:
    workspaces, clone = _claimed(tmp_path)
    if not _honors_filemode(clone):
        pytest.skip("this filesystem cannot store Unix modes (Windows host); the case runs in the Linux container")
    (clone / "main.tf").write_bytes(b"# mock source\n# change\n")
    (clone / "main.tf").chmod(0o755)

    _files, patch = workspaces.collect_diff(REQUEST)

    assert "100755" in patch
