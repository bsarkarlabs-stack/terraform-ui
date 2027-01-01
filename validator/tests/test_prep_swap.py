"""Host test for the package swap in sbe-prep-mirror.sh (swap_in).

The live package directory must never be removed before the new one is in place. A failed rename must restore the old
copy. The test extracts the real function text from the script and runs it with sh in a temporary folder.
"""

import os
import pathlib
import shutil
import subprocess
import tempfile

import pytest

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "sbe-prep-mirror.sh"
SH = shutil.which("sh")


def _function_text() -> str:
    text = SCRIPT.read_text(encoding="utf-8")
    begin = text.index("# swap_in begin")
    end = text.index("# swap_in end")
    return text[begin:end]


def _run(body: str, cwd: pathlib.Path) -> subprocess.CompletedProcess:
    script = _function_text() + "\n" + body + "\n"
    return subprocess.run([SH, "-c", script], cwd=cwd, capture_output=True, text=True, timeout=30)


@pytest.mark.skipif(SH is None, reason="needs sh (Git Bash on Windows)")
def test_swap_installs_into_an_empty_target(tmp_path):
    new = tmp_path / "new"
    new.mkdir()
    (new / "bin").write_text("new")
    target = tmp_path / "ver" / "arch"
    res = _run(f'swap_in "{new.as_posix()}" "{target.as_posix()}" && echo OK', tmp_path)
    assert res.returncode == 0, res.stderr
    assert (target / "bin").read_text() == "new"
    assert not new.exists()
    assert not (tmp_path / "ver" / "arch.old").exists()


@pytest.mark.skipif(SH is None, reason="needs sh (Git Bash on Windows)")
def test_swap_replaces_the_old_copy_and_removes_it_after_the_new_one_is_in(tmp_path):
    old = tmp_path / "arch"
    old.mkdir()
    (old / "bin").write_text("old")
    new = tmp_path / "new"
    new.mkdir()
    (new / "bin").write_text("new")
    res = _run(f'swap_in "{new.as_posix()}" "{old.as_posix()}" && echo OK', tmp_path)
    assert res.returncode == 0, res.stderr
    assert (old / "bin").read_text() == "new"
    assert not (tmp_path / "arch.old").exists()


@pytest.mark.skipif(SH is None, reason="needs sh (Git Bash on Windows)")
def test_failed_rename_restores_the_old_copy(tmp_path):
    # The staged directory does not exist, so the rename into place fails. The live copy must come back unchanged.
    old = tmp_path / "arch"
    old.mkdir()
    (old / "bin").write_text("old")
    missing = tmp_path / "missing-new"
    res = _run(f'swap_in "{missing.as_posix()}" "{old.as_posix()}"; echo "RC=$?"', tmp_path)
    assert "RC=1" in res.stdout, res.stdout + res.stderr
    assert (old / "bin").read_text() == "old"
    assert not (tmp_path / "arch.old").exists()


def test_publish_never_removes_the_live_directory_before_the_swap():
    text = SCRIPT.read_text(encoding="utf-8")
    assert 'rm -rf "$(dirname "$dest")"' not in text
    assert 'swap_in "$u" "$(dirname "$dest")"' in text
