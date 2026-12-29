"""Workspace path mapping and repository reference for the Cursor agent (E.13). Pure rules, no database.

- The platform runs in Docker and `work/` is a bind mount, so Cursor on the Windows host sees the same folder.
- The claim response returns the workspace name and the host-relative path `work/<name>`. The container path
  (the absolute path inside the API container) stays internal and is never returned.
- `SBE_WORKSPACE_HOST_ROOT` is used only to build the absolute host path in the response. It is optional.
- A name with `..`, an absolute path, a separator, a drive letter or a symlink is refused.
- The repository reference (remote, base branch, base commit) is validated here before it is recorded.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path, PurePath, PurePosixPath, PureWindowsPath

from app.services.workspace import REQUEST_ID_PATTERN

HOST_ROOT_ENV = "SBE_WORKSPACE_HOST_ROOT"
WORK_FOLDER = "work"  # the bind mount on the host, and the only folder a claim response points into
BASE_REF_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,119}$")
COMMIT_SHA_PATTERN = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
MAX_REMOTE_CHARS = 300


class WorkspacePathError(ValueError):
    """Safe to show to the agent. Never contains a container path or a host path."""


@dataclass(frozen=True)
class RepositoryReference:
    """What the claim records on the job attempt: where the source came from and the exact commit snapshotted."""

    remote: str
    base_ref: str
    base_commit_sha: str


@dataclass(frozen=True)
class WorkspaceLocation:
    """The part of the claim response that tells the Windows host where the workspace is."""

    workspace: str
    host_relative_path: str
    host_path: str | None


def checked_name(name: str) -> str:
    """A workspace name is a request id (`req-...`). Anything else is refused before any path is built."""
    if not isinstance(name, str) or not name:
        raise WorkspacePathError("Workspace name is empty.")
    if "/" in name or "\\" in name or ":" in name or ".." in name or name.startswith("."):
        raise WorkspacePathError("Workspace name must be a plain folder name inside the work folder.")
    if not REQUEST_ID_PATTERN.fullmatch(name):
        raise WorkspacePathError("Workspace name has an invalid format.")
    return name


def host_relative_path(name: str) -> str:
    """`work/<name>`. The only path form the claim response uses for the workspace."""
    return f"{WORK_FOLDER}/{checked_name(name)}"


def resolve_inside_root(work_root: Path, name: str) -> Path:
    """The container path of a workspace, checked to stay directly under the root and never through a symlink."""
    candidate = work_root / checked_name(name)
    if candidate.is_symlink():
        raise WorkspacePathError("Workspace folder is a symbolic link and is refused.")
    # A Windows junction is not reported by is_symlink(); resolve() follows it, so the parent check below refuses it.
    root = work_root.resolve()
    if candidate.resolve().parent != root:
        raise WorkspacePathError("Workspace folder resolves outside the work folder.")
    return candidate


def host_root_from_env(environ: Mapping[str, str]) -> str | None:
    value = environ.get(HOST_ROOT_ENV, "").strip()
    return value or None


def _host_flavour(host_root: str) -> type[PurePath]:
    if "\\" in host_root or PureWindowsPath(host_root).drive:
        return PureWindowsPath
    return PurePosixPath


def host_path(name: str, host_root: str | None) -> str | None:
    """The absolute host path of a workspace, or None when SBE_WORKSPACE_HOST_ROOT is not set.

    SBE_WORKSPACE_HOST_ROOT is the host path of the workspace root (the bind-mounted `work/` folder), so the
    workspace is `<host root>/<name>`. It must be absolute (drive form or POSIX form) and must not contain `..`.
    """
    if host_root is None:
        return None
    flavour = _host_flavour(host_root)
    root = flavour(host_root)
    if not root.is_absolute() or ".." in root.parts:
        raise WorkspacePathError(f"{HOST_ROOT_ENV} must be an absolute path without '..'.")
    return str(root / checked_name(name))


def workspace_location(name: str, host_root: str | None) -> WorkspaceLocation:
    """Everything the claim response shows about a workspace. The container path is not part of it."""
    return WorkspaceLocation(
        workspace=checked_name(name),
        host_relative_path=host_relative_path(name),
        host_path=host_path(name, host_root),
    )


_REF_FORBIDDEN = ("..", "//", "@{", "\\")


def validate_base_ref(ref: str) -> str:
    """A branch name such as `main`. A detached HEAD is recorded as `HEAD`."""
    if not BASE_REF_PATTERN.fullmatch(ref) or any(token in ref for token in _REF_FORBIDDEN) or ref.endswith("/"):
        raise WorkspacePathError("Base branch name is not valid.")
    return ref


def validate_commit_sha(sha: str) -> str:
    """A full lowercase object id (SHA-1 or SHA-256). Abbreviations are refused: the record must be exact."""
    if not COMMIT_SHA_PATTERN.fullmatch(sha):
        raise WorkspacePathError("Base commit must be a full commit id.")
    return sha


def repository_reference(remote: str, base_ref: str, base_commit_sha: str) -> RepositoryReference:
    """Validated reference. The remote is a local absolute path (D.1) and is stored, never returned to the agent."""
    if not remote or len(remote) > MAX_REMOTE_CHARS or remote.startswith("-"):
        raise WorkspacePathError("Repository reference is not valid.")
    if not os.path.isabs(remote) and not PureWindowsPath(remote).drive:
        raise WorkspacePathError("Repository reference must be a local absolute path.")
    return RepositoryReference(
        remote=remote,
        base_ref=validate_base_ref(base_ref),
        base_commit_sha=validate_commit_sha(base_commit_sha),
    )
