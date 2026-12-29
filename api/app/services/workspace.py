"""Disposable clone per request (T-2.3, T-2.4, T-2.7). The backend creates and deletes it.

Rules:
- git runs with list arguments and no shell, so request data can never become a command.
- A workspace folder is always `<root>/<request-id>`. The id must match a strict pattern, so
  no path can escape the root.
- The diff is produced by the backend from the clone (staged, never committed). The agent
  does not supply the diff or the file list.
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import stat
import subprocess
from collections.abc import Callable
from pathlib import Path

from app.discovery.config import ConnectionDetailError, local_source_path
from app.domain.secret_check import secret_rules_in

logger = logging.getLogger("sbe.workspace")

REQUEST_ID_PATTERN = re.compile(r"^req-[a-z0-9][a-z0-9-]{0,58}$")
DIFFS_FOLDER = "_diffs"  # starts with "_", so it can never be a request folder
GIT_TIMEOUT_SECONDS = 120
MAX_CHANGED_FILES = 200
# H4: file names that are never staged. Matched case-insensitively at any depth by git's own pathspec magic.
# A change to one of these files refuses the submission and names its path; it is never dropped silently.
SECRET_FILE_PATTERNS: tuple[str, ...] = (
    ".env",
    ".env.*",
    "*.tfvars",
    "*.tfvars.json",
    "*.pem",
    "*.key",
    "id_rsa*",
    "*.p12",
    "credentials*",
    "*.tfstate",  # terraform.tfstate and terraform.tfstate.backup
    "*.tfstate.*",
    "*.tfplan",
    ".terraform/**",
)


class WorkspaceError(RuntimeError):
    """Safe to show to the agent. Never contains the source URL or the local path."""


def _check_id(request_id: str) -> str:
    if not REQUEST_ID_PATTERN.fullmatch(request_id):
        raise WorkspaceError("Request id has an invalid format.")
    return request_id


def _run_git(args: list[str], cwd: Path | None = None) -> str:
    try:
        completed = subprocess.run(  # noqa: S603 - list arguments, no shell
            ["git", *args],  # noqa: S607 - git is found on PATH by design
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=GIT_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise WorkspaceError("Git could not run for this request.") from exc
    if completed.returncode != 0:
        # The real git error goes to the platform log only. The agent gets the generic text.
        logger.error("git %s failed (exit %s): %s", args[0], completed.returncode, completed.stderr.strip())
        raise WorkspaceError("Git failed for this request. Check the platform log.")
    return completed.stdout


class Workspaces:
    def __init__(self, root: Path, source_repo: str | None) -> None:
        self._root = root
        self._source = source_repo

    @property
    def root(self) -> Path:
        return self._root

    def path_for(self, request_id: str) -> Path:
        return self._root / _check_id(request_id)

    def create(self, request_id: str) -> str:
        """Clone the source into a fresh folder. Returns the folder name (relative to the root)."""
        if not self._source or self._source.startswith("-"):
            raise WorkspaceError("Source repository is not configured on the platform.")
        # D.1: the source is a local absolute path only. A URL or SSH address is refused before any git call.
        try:
            source = local_source_path(self._source)
        except ConnectionDetailError as exc:
            raise WorkspaceError("Source repository must be a local absolute path on the platform.") from exc
        if source is None:
            raise WorkspaceError("Source repository is not configured on the platform.")
        path = self.path_for(request_id)
        self._root.mkdir(parents=True, exist_ok=True)
        self.remove(request_id)  # a stale folder from an earlier crash is replaced, never reused
        try:
            # --no-local: the clone is made by git's transport, not by copying or linking the source's object files.
            # A local clone's object copy missed the HEAD commit in the acceptance stack (intermittent claim failure).
            _run_git(["clone", "--depth", "1", "--quiet", "--no-local", "--", str(source), str(path)])
        except WorkspaceError:
            self.remove(request_id)  # failure: never leave a half-made clone behind (T2-06)
            raise
        return path.name

    def base_snapshot(self, request_id: str) -> tuple[str, str]:
        """(base branch, base commit) of the clone made by create(). Read-only: no fetch, no commit.

        Returns the raw git values. The caller validates them (workspace_paths.repository_reference) before recording.
        """
        path = self.path_for(request_id)
        if not path.is_dir():
            raise WorkspaceError("Workspace for this request does not exist.")
        commit = _run_git(["rev-parse", "--verify", "HEAD^{commit}"], cwd=path).strip()
        # A detached HEAD reports "HEAD" here, which the validator records as the base branch.
        branch = _run_git(["rev-parse", "--abbrev-ref", "HEAD"], cwd=path).strip()
        return branch, commit

    def list_request_folders(self) -> list[str]:
        """Request-shaped folder names under the root. Used by the recovery pass to find orphans (B.6)."""
        if not self._root.is_dir():
            return []
        return sorted(
            entry.name for entry in self._root.iterdir() if entry.is_dir() and REQUEST_ID_PATTERN.fullmatch(entry.name)
        )

    def remove(self, request_id: str) -> None:
        path = self.path_for(request_id)
        if path.exists():
            # git marks object files read-only; Windows refuses to delete them unless they are made writable first.
            shutil.rmtree(path, onexc=_make_writable_and_retry)

    def collect_diff(self, request_id: str) -> tuple[tuple[str, ...], str]:
        """Stage everything in the clone and read the file list and patch. Nothing is committed.

        The patch is scanned for secrets before it is returned, so a refused patch never leaves this function.
        The caller stores exactly this returned string (save_diff), so the scanned text is the stored text.
        """
        path = self.path_for(request_id)
        if not path.is_dir():
            raise WorkspaceError("Workspace for this request does not exist.")
        secret_changes = _secret_file_changes(path)
        if secret_changes:
            raise WorkspaceError(
                "Submission refused: a changed file has a secret-like name and cannot be submitted: "
                f"{', '.join(secret_changes)}. Nothing was stored. Remove the change and submit again."
            )
        # The exclusion is git's own pathspec magic: git does not stage a secret-named file at all.
        _run_git(["add", "-A", "--", ".", *_secret_pathspecs(exclude=True)], cwd=path)
        names = _run_git(["diff", "--cached", "--name-only", "-z"], cwd=path)
        files = tuple(name for name in names.split("\0") if name)
        if len(files) > MAX_CHANGED_FILES:
            raise WorkspaceError(f"Too many changed files (limit {MAX_CHANGED_FILES}).")
        for name in files:
            _check_relative(name)
        patch = _run_git(["diff", "--cached", "--no-color", "--binary"], cwd=path)
        _refuse_secret_patch(patch)
        return files, patch

    def save_diff(self, request_id: str, patch: str) -> str:
        """Write the patch under _diffs/ and return its file name (the diff reference).

        Second check at the storage point: a patch with a secret is refused here too, and nothing is written.
        """
        _refuse_secret_patch(patch)
        folder = self._root / DIFFS_FOLDER
        folder.mkdir(parents=True, exist_ok=True)
        name = f"{_check_id(request_id)}.patch"
        # write_bytes, not write_text: text mode turns "\n" into "\r\n" on Windows, and the stored bytes must be
        # the scanned and hashed text (diff_sha256 is computed over patch.encode("utf-8")).
        (folder / name).write_bytes(patch.encode("utf-8"))
        return f"{DIFFS_FOLDER}/{name}"


def _make_writable_and_retry(func: Callable[[str], object], path: str, exc: BaseException) -> None:
    # Only unlink and rmdir are retried after the owner write bit is added. shutil's fd-based walk also reports
    # os.open, os.scandir and others here, and those need their own arguments, so the original error is raised.
    if func not in (os.unlink, os.rmdir):
        raise exc
    # Add the owner write bit and keep every other bit. A plain S_IWRITE would drop read and
    # execute on Linux, so the retry could not list the folder ("Permission denied" on .git).
    os.chmod(path, os.stat(path).st_mode | stat.S_IWRITE)
    func(path)


def _secret_pathspecs(*, exclude: bool) -> list[str]:
    """git pathspecs for SECRET_FILE_PATTERNS. exclude=True makes them exclusions for `git add`."""
    magic = "exclude,glob,icase" if exclude else "glob,icase"
    return [f":({magic})**/{pattern}" for pattern in SECRET_FILE_PATTERNS]


def _secret_file_changes(path: Path) -> tuple[str, ...]:
    """Paths of secret-named files that the agent created, changed or deleted (untracked files included).

    Unchanged tracked secret-named files are not listed: they are not a change, and git does not stage them.
    """
    output = _run_git(
        ["status", "--porcelain=v1", "-z", "--untracked-files=all", "--", *_secret_pathspecs(exclude=False)],
        cwd=path,
    )
    # Porcelain v1 -z: each entry is "XY <path>" followed by NUL. Staging has not run yet, so no rename entries.
    return tuple(entry[3:] for entry in output.split("\0") if len(entry) > 3)


def _check_relative(name: str) -> None:
    """A changed file must be a plain relative path inside the clone (T2-07)."""
    parts = Path(name).parts
    if Path(name).is_absolute() or name.startswith(("/", "\\")) or ".." in parts or ":" in name:
        raise WorkspaceError("A changed file path points outside the workspace. Submission refused.")
    if parts and parts[0] == ".git":
        raise WorkspaceError("Changes inside .git are not allowed. Submission refused.")


def _refuse_secret_patch(patch: str) -> None:
    """H4: a patch that matches a secret rule is refused before it is stored or returned (B.8).

    The message names the rule only. It never quotes the patch or the matched text, and nothing is stored.
    """
    rules = secret_rules_in(patch)
    if rules:
        raise WorkspaceError(
            f"Submission refused: the change contains a secret (rule: {', '.join(rules)}). "
            "Nothing was stored. Remove the value and submit again."
        )
