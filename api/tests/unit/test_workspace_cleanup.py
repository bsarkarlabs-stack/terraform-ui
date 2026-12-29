"""Cleanup of a workspace folder that cannot be removed in one go (phase C, T-2.4 and T2-06 follow-up).

The retry handler must not call os.open (or os.scandir) with the wrong arguments. The error it gets from shutil is the
one that is raised. Reproduces the TypeError seen in the acceptance stack: "open() missing required argument 'flags'".
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest

from app.services.workspace import _make_writable_and_retry


def test_retry_for_os_open_raises_the_original_error_not_a_type_error(tmp_path: Path) -> None:
    denied = PermissionError(13, "Permission denied", str(tmp_path))
    with pytest.raises(PermissionError) as raised:
        _make_writable_and_retry(os.open, str(tmp_path), denied)
    assert raised.value is denied


def test_retry_for_scandir_raises_the_original_error(tmp_path: Path) -> None:
    denied = PermissionError(13, "Permission denied", str(tmp_path))
    with pytest.raises(PermissionError) as raised:
        _make_writable_and_retry(os.scandir, str(tmp_path), denied)
    assert raised.value is denied


def test_retry_for_unlink_makes_the_file_writable_and_removes_it(tmp_path: Path) -> None:
    locked = tmp_path / "object"
    locked.write_text("x", encoding="utf-8")
    os.chmod(locked, 0o444)
    _make_writable_and_retry(os.unlink, str(locked), PermissionError(13, "denied"))
    assert not locked.exists()


@pytest.mark.skipif(not shutil._use_fd_functions, reason="shutil uses the path-based walk on this platform")
def test_rmtree_with_fd_walk_reports_the_permission_error_not_a_type_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A subfolder that cannot be opened: shutil's fd-based walk calls os.open, and the handler must re-raise."""
    victim = tmp_path / "req-locked"
    (victim / "inner").mkdir(parents=True)
    real_open = os.open

    def refuse_inner(path: object, flags: int, mode: int = 0o777, *, dir_fd: int | None = None) -> int:
        if path == "inner" and dir_fd is not None:
            raise PermissionError(13, "Permission denied", "inner")
        return real_open(path, flags, mode, dir_fd=dir_fd)

    monkeypatch.setattr(os, "open", refuse_inner)
    with pytest.raises(PermissionError):
        shutil.rmtree(victim, onexc=_make_writable_and_retry)
