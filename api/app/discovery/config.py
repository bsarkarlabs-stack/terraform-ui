"""Discovery connection detail rules (phase 02d, D.1). Pure validation: no database, no network, no subprocess.

- D1-1 AWS account connection detail: read role reference, region label and environment. A 12-digit account ID is
  refused in every field, and an ARN is refused as a role reference. A role reference is a short name only.
- D1-2 Repository connection detail: repository reference (owner/name) and default branch. The source is the local
  path in SBE_SOURCE_REPO. A URL or an SSH address is refused, because the GitHub connection is not part of this
  stage. The public view never returns the local path.
- D1-3 SBE_DISCOVERY_MINUTES is read once in app/config.py (0 disables the scheduled discovery).
- H5 `resolve_project_source`: a project reads the Terraform source of its own repository connection only.
  SBE_SOURCE_REPO is the local development default (APP_ENV=local) for a project without a connection, and is never
  used for a project that has one.

Error messages name the field and the reason, never the rejected value, so an account ID is not echoed into logs or
responses.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

from app.db.schema import ENVIRONMENTS
from app.domain.environment_types import normalise_for_storage
from app.integrations.aws_discovery import DiscoveryConfigError, validate_region, validate_role_ref

# A 12-digit AWS account ID, written plainly or with at most one space or hyphen between adjacent digits. It must not
# be part of a longer digit run (13 or more digits, with or without separators), so the lookarounds check both sides.
_ACCOUNT_ID_ANYWHERE: Final = re.compile(r"(?<!\d)(?<!\d[ -])\d(?:[ -]?\d){11}(?!\d)(?![ -]\d)")
_REPO_REF_RE: Final = re.compile(r"[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}")
_BRANCH_RE: Final = re.compile(r"[A-Za-z0-9._/-]{1,120}")
# A URL (scheme://...) or an SSH address (user@host:path) is a remote source, which this stage does not connect.
_REMOTE_SOURCE_RE: Final = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*://|[^/\\]+@[^/\\]+:")


class ConnectionDetailError(ValueError):
    """A connection detail is refused. `field` names the input; the message never contains the value."""

    def __init__(self, field_name: str, reason: str) -> None:
        super().__init__(f"{field_name}: {reason}")
        self.field = field_name
        self.reason = reason


def has_account_id(value: str) -> bool:
    """True when a 12-digit AWS account ID appears anywhere in the value (D1-1: refused in every field)."""
    return _ACCOUNT_ID_ANYWHERE.search(value) is not None


def refuse_account_id(field_name: str, value: str | None) -> None:
    if value is not None and has_account_id(value):
        raise ConnectionDetailError(field_name, "an AWS account ID is not allowed here; use a reference name")


def check_repo_ref(repo_ref: str) -> None:
    """D1-2: the repository reference is owner/name, with no account ID."""
    refuse_account_id("repo_ref", repo_ref)
    if _REPO_REF_RE.fullmatch(repo_ref) is None:
        raise ConnectionDetailError("repo_ref", "use owner/name")


def check_default_branch(default_branch: str) -> None:
    """D1-2: a plain branch name. A leading dash, a '..' sequence, or a trailing '/' or '.' is refused."""
    refuse_account_id("default_branch", default_branch)
    if _BRANCH_RE.fullmatch(default_branch) is None or default_branch.startswith("-") or ".." in default_branch:
        raise ConnectionDetailError("default_branch", "use a plain branch name")
    if default_branch.endswith(("/", ".")):
        raise ConnectionDetailError("default_branch", "use a plain branch name")


@dataclass(frozen=True)
class AwsAccountConnectionDetail:
    read_role_ref: str | None
    region_label: str
    environment: str

    @classmethod
    def create(
        cls,
        *,
        read_role_ref: str | None,
        region_label: str,
        environment: str,
    ) -> AwsAccountConnectionDetail:
        refuse_account_id("read_role_ref", read_role_ref)
        refuse_account_id("region_label", region_label)
        refuse_account_id("environment", environment)
        if read_role_ref is not None:
            try:
                validate_role_ref(read_role_ref)
            except DiscoveryConfigError as exc:
                raise ConnectionDetailError("read_role_ref", "use a short reference name, not an ARN") from exc
        try:
            validate_region(region_label)
        except DiscoveryConfigError as exc:
            raise ConnectionDetailError("region_label", "must look like an AWS region name") from exc
        if environment not in ENVIRONMENTS:
            raise ConnectionDetailError("environment", f"must be one of: {', '.join(ENVIRONMENTS)}")
        # Stored as the type: the legacy "other" is written as "custom" (app/domain/environment_types.py).
        return cls(
            read_role_ref=read_role_ref,
            region_label=region_label,
            environment=normalise_for_storage(environment),
        )

    def public(self) -> dict[str, str | None]:
        return {
            "read_role_ref": self.read_role_ref,
            "region_label": self.region_label,
            "environment": self.environment,
        }


def local_source_path(source_repo: str | None) -> Path | None:
    """SBE_SOURCE_REPO as an absolute local path. Unset or blank means no source. A URL or SSH address is refused."""
    if source_repo is None or not source_repo.strip():
        return None
    value = source_repo.strip()
    if _REMOTE_SOURCE_RE.search(value) is not None:
        raise ConnectionDetailError("source_repo", "only a local path is connected in this stage")
    path = Path(value)
    if not path.is_absolute():
        raise ConnectionDetailError("source_repo", "the local path must be absolute")
    return path


def source_repo_from_environ(environ: Mapping[str, str]) -> str | None:
    """The raw SBE_SOURCE_REPO value. Validation happens in `local_source_path`."""
    return environ.get("SBE_SOURCE_REPO")


# H5 (architect review, owner direction 29 Dec 2026): the Terraform source is project-scoped. SBE_SOURCE_REPO is no
# longer the source of every project; it is only the local development default.
LOCAL_APP_ENV: Final = "local"
RESOLVED: Final = "resolved"


@dataclass(frozen=True)
class ProjectSource:
    """The Terraform source one project may read. `path` is None when the source is not configured. `reason` is a
    short code, never a value. The path is private: `public()` never returns it."""

    path: Path | None = field(repr=False)
    origin: str | None
    reason: str

    def public(self) -> dict[str, str | None]:
        return {
            "state": "configured" if self.path is not None else "not_configured",
            "origin": self.origin,
            "reason": self.reason,
        }


def _not_configured(reason: str) -> ProjectSource:
    return ProjectSource(path=None, origin=None, reason=reason)


def _from_connection(connection_source: str | None) -> ProjectSource:
    """The connection's own source reference. Blank or invalid is not configured; it never falls back to a global."""
    if connection_source is None or not connection_source.strip():
        return _not_configured("connection_without_source")
    try:
        path = local_source_path(connection_source)
    except ConnectionDetailError:
        return _not_configured("connection_source_invalid")  # the rejected value is never echoed
    if path is None:
        return _not_configured("connection_without_source")
    return ProjectSource(path=path, origin="connection", reason=RESOLVED)


def resolve_project_source(
    *,
    has_connection: bool,
    connection_source: str | None,
    environ: Mapping[str, str],
) -> ProjectSource:
    """H5: a project's Terraform source comes only from its own repository connection.

    - A project with a connection reads only that connection's source reference. SBE_SOURCE_REPO is never read for it.
    - A connection with no source reference, or an invalid one, is not configured. It never falls back to a global
      value.
    - A project with no connection is not configured. The one exception is the local development setting
      (APP_ENV=local), where SBE_SOURCE_REPO is the default sample source (origin `local_default`).
    """
    if has_connection:
        return _from_connection(connection_source)
    if environ.get("APP_ENV") == LOCAL_APP_ENV:
        try:
            local = local_source_path(environ.get("SBE_SOURCE_REPO"))
        except ConnectionDetailError:
            return _not_configured("local_default_invalid")
        if local is None:
            return _not_configured("no_local_default")
        return ProjectSource(path=local, origin="local_default", reason=RESOLVED)
    return _not_configured("no_connection")


@dataclass(frozen=True)
class RepositoryConnectionDetail:
    repo_ref: str
    default_branch: str
    source_path: Path | None = field(default=None, repr=False)

    @classmethod
    def create(cls, *, repo_ref: str, default_branch: str, source_repo: str | None) -> RepositoryConnectionDetail:
        check_repo_ref(repo_ref)
        check_default_branch(default_branch)
        return cls(repo_ref=repo_ref, default_branch=default_branch, source_path=local_source_path(source_repo))

    def public(self) -> dict[str, str]:
        """Sanitized view: the reference and the branch only. The local source path is never included."""
        return {"repo_ref": self.repo_ref, "default_branch": self.default_branch}
