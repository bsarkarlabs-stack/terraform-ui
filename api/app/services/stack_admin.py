"""Target and stack creation rules (architecture gap GAP-1, 29 Dec 2026). Pure checks and one source lookup; the router
handles HTTP, the database writes and the audit rows.

- A stack's source directory must be a root stack of the verified Terraform source (SBE_SOURCE_REPO). The check reads
  files only (app/discovery/terraform_source.py, no subprocess). An absolute path, a '..' or '.' segment, a backslash,
  a doubled slash and an AWS account ID are refused by syntax before the source is read.
- A state key reference is a short name, never an ARN, an account ID or a secret. GAP-4 makes it unique per project.
- A target environment must be the same as its AWS account environment (D-031).

Errors are ConnectionDetailError (field and reason). The value is never echoed, so it cannot reach a log or response.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, Final

from sqlalchemy import Connection, select

from app.db.schema import repository_connections
from app.discovery.config import ConnectionDetailError, has_account_id
from app.discovery.source_registry import linked_path
from app.discovery.terraform_source import discover_terraform_source
from app.domain.environment_types import same_type

SOURCE_DIR_RE: Final = re.compile(r"[A-Za-z0-9_.][A-Za-z0-9_./-]{0,199}")
STATE_KEY_RE: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,119}")
TARGET_KEY_RE: Final = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")
ROOT_DIR: Final = "."


def check_source_dir(source_dir: str) -> str:
    """Syntax only: a relative path inside the source. The root stack is '.'."""
    if has_account_id(source_dir):
        raise ConnectionDetailError("source_dir", "an AWS account ID is not allowed here")
    if source_dir == ROOT_DIR:
        return source_dir
    if SOURCE_DIR_RE.fullmatch(source_dir) is None or "\\" in source_dir or "//" in source_dir:
        raise ConnectionDetailError("source_dir", "use a relative folder path inside the source")
    if source_dir.endswith("/") or any(part in ("", ".", "..") for part in source_dir.split("/")):
        raise ConnectionDetailError("source_dir", "use a relative folder path inside the source")
    return source_dir


def check_state_key_ref(state_key_ref: str) -> str:
    """A reference name only: no account ID, no ARN, and a short plain name."""
    if has_account_id(state_key_ref) or "arn:" in state_key_ref.lower():
        raise ConnectionDetailError("state_key_ref", "use a reference name, not an ID or ARN")
    if STATE_KEY_RE.fullmatch(state_key_ref) is None:
        raise ConnectionDetailError("state_key_ref", "use a short reference name")
    return state_key_ref


def linked_source_name(conn: Connection, project_id: Any, repository_label: str) -> str | None:
    """The local source a repository of this project is linked to (D6), by name. None when it is not linked."""
    return conn.execute(
        select(repository_connections.c.source_name).where(
            repository_connections.c.project_id == project_id,
            repository_connections.c.label == repository_label,
        )
    ).scalar_one_or_none()


def stack_dirs_in_source(
    read_source: Callable[[], Path | None],
    *,
    conn: Connection | None = None,
    project_id: Any = None,
    repository_label: str | None = None,
    environ: Mapping[str, str] = os.environ,
) -> frozenset[str]:
    """The root stacks of the source a stack is created from: the repository's linked local source when the stack
    names a linked repository (D6), otherwise the configured verified source. The path comes from the server's
    registry, never from the request. No source, or an unreadable one, gives a refusal."""
    root: Path | None = None
    if conn is not None and repository_label:
        name = linked_source_name(conn, project_id, repository_label)
        if name:
            path = linked_path(name, environ)
            if path is None:
                raise ConnectionDetailError("repository_label", "the linked source is not in the source registry")
            root = Path(path)
    if root is None:
        root = read_source()
    if root is None:
        raise ConnectionDetailError("source_dir", "no verified Terraform source is configured")
    try:
        discovered = discover_terraform_source(root)
    except (ValueError, NotADirectoryError) as exc:
        raise ConnectionDetailError("source_dir", "the configured Terraform source cannot be read") from exc
    return frozenset(discovered.stacks)


def require_stack_in_source(source_dir: str, stacks: frozenset[str]) -> None:
    if source_dir not in stacks:
        raise ConnectionDetailError("source_dir", "not a stack folder in the verified Terraform source")


def check_target_matches_account_environment(target_environment: str, account_environment: str) -> None:
    """D-031: a target must use the same environment type as its AWS account. The values are not echoed."""
    if not same_type(target_environment, account_environment):
        raise ConnectionDetailError("environment", "must match the AWS account environment")


def stack_ref(target_key: str, source_dir: str) -> str:
    """The stable name of one stack in a project: target key, a colon, then the source folder."""
    return f"{target_key}:{source_dir}"


def check_depends_on(depends_on: str) -> str:
    """A dependency names one stack as target_key:source_dir. The value is not echoed."""
    if has_account_id(depends_on) or "arn:" in depends_on.lower():
        raise ConnectionDetailError("depends_on", "use a stack name, not an ID or ARN")
    target_key, separator, source_dir = depends_on.partition(":")
    if separator != ":" or TARGET_KEY_RE.fullmatch(target_key) is None:
        raise ConnectionDetailError("depends_on", "use target-key:source-folder")
    try:
        check_source_dir(source_dir)
    except ConnectionDetailError as exc:
        raise ConnectionDetailError("depends_on", "use target-key:source-folder") from exc
    return stack_ref(target_key, source_dir)


def dependency_creates_cycle(edges: dict[str, str], stack: str, depends_on: str) -> bool:
    """True when adding stack -> depends_on closes a loop, including a stack that names itself."""
    if stack == depends_on:
        return True
    seen: set[str] = set()
    current: str | None = depends_on
    while current is not None and current not in seen:
        if current == stack:
            return True
        seen.add(current)
        current = edges.get(current)
    return False
