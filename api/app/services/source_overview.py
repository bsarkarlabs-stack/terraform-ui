"""Read-only overview of a named local source for the project wizard: branches, recent commits, the last change, and the
Terraform stacks and modules on one branch.

Git only reads the source (for-each-ref, log, show, archive). A branch is read from its archive in a temporary folder,
so the source checkout is never touched. The source path is never returned; callers get names and relative paths.
"""

from __future__ import annotations

import io
import re
import subprocess
import tarfile
import tempfile
from pathlib import Path
from typing import Any

from app.discovery.terraform_source import discover_terraform_source
from app.services import workspace as git_runner

BRANCH_RE = re.compile(r"(?!.*\.\.)(?![/-])[A-Za-z0-9._/-]{1,128}")
MAX_BRANCHES = 50
MAX_COMMITS = 10
MAX_FILES = 100
MAX_ARCHIVE_BYTES = 50 * 1024 * 1024
ARCHIVE_TIMEOUT_SECONDS = 60


class OverviewError(ValueError):
    """A refusal. `reason` is a short code only; it never contains a path."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _safe_options(root: Path) -> tuple[str, ...]:
    # Trust this one registered source for the call only. The image's global safe.directory list is not widened.
    return ("-c", f"safe.directory={root}")


def _numstat(lines: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line in lines.splitlines()[:MAX_FILES]:
        parts = line.split("\t", 2)
        if len(parts) != 3:
            continue
        added, deleted, path = parts
        rows.append(
            {
                "path": path,
                "added": int(added) if added.isdigit() else None,
                "deleted": int(deleted) if deleted.isdigit() else None,
            }
        )
    return rows


def overview(root: Path, branch: str | None) -> dict[str, Any]:
    token = git_runner._GIT_EXTRA.set(_safe_options(root))
    try:
        branches = [
            name
            for name in git_runner._run_git(
                ["for-each-ref", "--format=%(refname:short)", "--sort=refname", "refs/heads"], cwd=root
            ).splitlines()
            if name
        ][:MAX_BRANCHES]
        if branch is None:
            branch = branches[0] if branches else None
        if branch is None:
            return {"branch": None, "branches": [], "commits": [], "last_change": [], "stacks": [], "modules": []}
        if BRANCH_RE.fullmatch(branch) is None or branch not in branches:
            raise OverviewError("unknown_branch")

        log = git_runner._run_git(
            ["log", f"-n{MAX_COMMITS}", "--format=%H%x1f%s%x1f%cI", f"refs/heads/{branch}"], cwd=root
        )
        commits = []
        for line in log.splitlines():
            full, subject, when = (line.split("\x1f") + ["", "", ""])[:3]
            commits.append({"sha": full[:10], "subject": subject, "committed_at": when})
        last_sha = log.split("\x1f", 1)[0] if log else ""
        last_change = (
            _numstat(git_runner._run_git(["show", "--numstat", "--format=", last_sha], cwd=root)) if last_sha else []
        )

        args = ["archive", "--format=tar", f"refs/heads/{branch}"]
        # Read only; list arguments, no shell. git is found on PATH, as in the workspace service.
        archive = subprocess.run(  # noqa: S603
            ["git", *git_runner._GIT_SAFE_OPTIONS, *_safe_options(root), *args],  # noqa: S607
            cwd=root,
            env=git_runner._git_env(),
            capture_output=True,
            timeout=ARCHIVE_TIMEOUT_SECONDS,
            check=False,
        )
        if archive.returncode != 0 or len(archive.stdout) > MAX_ARCHIVE_BYTES:
            raise OverviewError("archive_unavailable")
    finally:
        git_runner._GIT_EXTRA.reset(token)

    with tempfile.TemporaryDirectory(prefix="sbe-overview-") as scratch:
        with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as tar:
            tar.extractall(scratch, filter="data")  # the data filter refuses links and paths outside the folder
        found = discover_terraform_source(Path(scratch))
    return {
        "branch": branch,
        "branches": branches,
        "commits": commits,
        "last_change": last_change,
        "stacks": sorted(found.stacks),
        "modules": sorted(found.modules),
        "discovery_errors": len(found.errors),
    }
