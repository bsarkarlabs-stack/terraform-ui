"""T-E03 (verified diff reference): the stored patch is read only when it is the one bound at submit.

Real git on a temporary source repository, no database and no network. Each refusal leaves the stored bytes and the
binding unchanged and returns no patch text.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path

import pytest

from app.services.workspace import WorkspaceError, Workspaces
from app.services.workspace_binding import SourceBinding

REQUEST = "req-0301"
OTHER = "req-0302"


def git(cwd: Path, *args: str) -> str:
    identity = ["-c", "user.name=t", "-c", "user.email=t@sbe.invalid", "-c", "core.autocrlf=false"]
    done = subprocess.run(["git", *identity, *args], cwd=cwd, capture_output=True, check=True)  # noqa: S603, S607
    return done.stdout.decode("utf-8").strip()


class Resolver:
    def __init__(self, source: Path) -> None:
        self.value = SourceBinding(source=source, stack_dir="network", session_id="session-a")

    def __call__(self, request_code: str) -> SourceBinding:
        return self.value


@pytest.fixture
def source(tmp_path: Path) -> Path:
    repo = tmp_path / "source"
    (repo / "network").mkdir(parents=True)
    (repo / "network" / "notes.txt").write_bytes(b"one\n")
    git(repo, "init", "-q", "-b", "main")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    return repo


@pytest.fixture
def workspaces(tmp_path: Path, source: Path) -> Workspaces:
    return Workspaces(tmp_path / "work", None, Resolver(source))


def submit(workspaces: Workspaces, text: str, request: str = REQUEST) -> tuple[str, str]:
    """Claim, change one file, collect and store. Returns (diff reference, digest) and removes the clone."""
    workspaces.create(request)
    (workspaces.path_for(request) / "network" / "notes.txt").write_bytes(text.encode("utf-8"))
    _, patch = workspaces.collect_diff(request)
    ref = workspaces.save_diff(request, patch)
    workspaces.remove(request)
    return ref, hashlib.sha256(patch.encode("utf-8")).hexdigest()


def binding_file(workspaces: Workspaces, request: str = REQUEST) -> Path:
    return workspaces.state_root / "bindings" / f"{request}.json"


def test_bound_diff_is_read_back_as_the_exact_stored_text(workspaces: Workspaces) -> None:
    ref, digest = submit(workspaces, "two\n")
    patch = workspaces.verified_diff(REQUEST, digest)
    assert "+two" in patch
    assert hashlib.sha256(patch.encode("utf-8")).hexdigest() == digest
    assert (workspaces.root / ref).read_bytes() == patch.encode("utf-8")


def test_digest_of_another_revision_is_refused(workspaces: Workspaces) -> None:
    _, digest = submit(workspaces, "two\n")
    with pytest.raises(WorkspaceError, match="does not match the submitted revision"):
        workspaces.verified_diff(REQUEST, "0" * 64)
    assert workspaces.verified_diff(REQUEST, digest)  # the refusal changed nothing


def test_edited_stored_patch_is_refused_and_its_text_is_not_returned(workspaces: Workspaces) -> None:
    ref, digest = submit(workspaces, "two\n")
    (workspaces.root / ref).write_bytes(b"diff --git a/x b/x\n+injected\n")
    with pytest.raises(WorkspaceError, match="changed after it was bound") as info:
        workspaces.verified_diff(REQUEST, digest)
    assert "injected" not in str(info.value)


def test_a_later_submission_makes_the_earlier_digest_stale(workspaces: Workspaces) -> None:
    _, first_digest = submit(workspaces, "two\n")
    _, second_digest = submit(workspaces, "three\n")
    assert "+three" in workspaces.verified_diff(REQUEST, second_digest)
    with pytest.raises(WorkspaceError):
        workspaces.verified_diff(REQUEST, first_digest)


@pytest.mark.parametrize(
    "reference",
    [
        "_diffs/../bindings/req-0301.json",
        "../_diffs/req-0301.patch",
        "_diffs/req-0301.patch/../../x",
        "_diffs/req-0302.patch",  # another request's name
        "elsewhere/req-0301.patch",
        "_diffs/req-0301.PATCH",
    ],
)
def test_reference_outside_this_requests_diff_folder_is_refused(workspaces: Workspaces, reference: str) -> None:
    _, digest = submit(workspaces, "two\n")
    file = binding_file(workspaces)
    data = json.loads(file.read_text(encoding="utf-8"))
    data["diff_ref"] = reference
    file.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(WorkspaceError, match="not a stored diff of this request"):
        workspaces.verified_diff(REQUEST, digest)


def test_claim_without_a_stored_diff_is_refused(workspaces: Workspaces) -> None:
    workspaces.create(REQUEST)
    with pytest.raises(WorkspaceError, match="No diff is bound"):
        workspaces.verified_diff(REQUEST, "0" * 64)


def test_missing_binding_is_refused(workspaces: Workspaces) -> None:
    with pytest.raises(WorkspaceError, match="has no binding"):
        workspaces.verified_diff(REQUEST, "0" * 64)


def test_missing_stored_file_is_refused(workspaces: Workspaces) -> None:
    ref, digest = submit(workspaces, "two\n")
    (workspaces.root / ref).unlink()
    with pytest.raises(WorkspaceError, match="missing or is a link"):
        workspaces.verified_diff(REQUEST, digest)


def test_stored_patch_replaced_by_a_link_is_refused(workspaces: Workspaces, tmp_path: Path) -> None:
    ref, digest = submit(workspaces, "two\n")
    target = tmp_path / "outside.patch"
    target.write_bytes((workspaces.root / ref).read_bytes())
    (workspaces.root / ref).unlink()
    try:
        os.symlink(target, workspaces.root / ref)
    except OSError as exc:  # no symlink privilege on this host: NOT RUN here, reported as such
        pytest.skip(f"NOT RUN: symlink creation refused by the host ({exc.__class__.__name__})")
    with pytest.raises(WorkspaceError, match="missing or is a link"):
        workspaces.verified_diff(REQUEST, digest)
