"""Which repository files may enter a sanitized source workspace (Stage E.14). Pure rules, no I/O.

The caller passes repository-relative paths (for example from `git archive` or `git ls-files`) and, optionally, the
text of some of them. The module returns the paths to include and the paths to exclude, each with a reason code.

- Only paths and reason codes leave this module. Content is never returned, and a matched secret value is never
  returned. The secret check (`secret_check.secret_rules_in`) reports rule names only.
- The first matching rule decides the reason. Path safety is checked first, so an absolute or traversing path is
  never trusted.
- Name rules are case-insensitive and apply at any depth. Git history (`.git`) is excluded as a whole directory.
- Fail closed: an unknown or unsafe path is excluded, never included.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from fnmatch import fnmatchcase
from typing import Final, Literal

from app.domain.secret_check import secret_rules_in

ReasonCode = Literal[
    "unsafe-path",
    "git-metadata",
    "terraform-state",
    "terraform-plan",
    "terraform-local-cache",
    "env-file",
    "tfvars-file",
    "secret-name",
    "secret-content",
]

GIT_DIRECTORY: Final = ".git"
TERRAFORM_CACHE_DIRECTORY: Final = ".terraform"
# Allowed example files keep the `.example` suffix and are never excluded by the rules below.
EXAMPLE_SUFFIX: Final = ".example"
# File-name patterns that are never sanitized in. Same names as the workspace secret list (H4), matched lower-case.
SECRET_NAME_PATTERNS: Final[tuple[str, ...]] = ("*.pem", "*.key", "id_rsa*", "*.p12", "credentials*")
TERRAFORM_STATE_SUFFIXES: Final[tuple[str, ...]] = (".tfstate", ".tfstate.backup")
TERRAFORM_PLAN_NAMES: Final[tuple[str, ...]] = ("tfplan", "*.tfplan", "*.tfplan.json")
TFVARS_SUFFIXES: Final[tuple[str, ...]] = (".tfvars", ".tfvars.json")


@dataclass(frozen=True, slots=True)
class Exclusion:
    """One excluded path. `path` is the repository-relative name; `rules` holds secret rule names only."""

    path: str
    reason: ReasonCode
    rules: tuple[str, ...] = field(default=())


@dataclass(frozen=True, slots=True)
class SourceSelection:
    included: tuple[str, ...]
    excluded: tuple[Exclusion, ...]


def _unsafe(path: str) -> bool:
    if not path or "\x00" in path or "\\" in path or path.startswith("/"):
        return True
    parts = path.split("/")
    if any(part in ("", ".", "..") for part in parts):
        return True
    return ":" in parts[0]  # a drive letter or scheme prefix is not a repository-relative path


def _is_env_file(name: str) -> bool:
    return (name == ".env" or name.startswith(".env.")) and not name.endswith(EXAMPLE_SUFFIX)


def _is_tfvars_file(name: str) -> bool:
    return name.endswith(TFVARS_SUFFIXES) and not name.endswith(EXAMPLE_SUFFIX)


def _is_terraform_state(name: str) -> bool:
    return name.endswith(TERRAFORM_STATE_SUFFIXES) or ".tfstate." in name


def _is_terraform_plan(name: str) -> bool:
    return any(_matches(name, pattern) for pattern in TERRAFORM_PLAN_NAMES)


def _is_secret_name(name: str) -> bool:
    return any(_matches(name, pattern) for pattern in SECRET_NAME_PATTERNS)


def _matches(name: str, pattern: str) -> bool:
    return fnmatchcase(name.lower(), pattern.lower())


def _name_reason(path: str) -> ReasonCode | None:
    """The reason a path is excluded by its name or location alone, or None when the name is allowed."""
    parts = path.split("/")
    name = parts[-1].lower()
    lowered_dirs = {part.lower() for part in parts[:-1]}
    if GIT_DIRECTORY in lowered_dirs or name == GIT_DIRECTORY:
        return "git-metadata"
    if TERRAFORM_CACHE_DIRECTORY in lowered_dirs:
        return "terraform-local-cache"
    if _is_terraform_state(name):
        return "terraform-state"
    if _is_terraform_plan(name):
        return "terraform-plan"
    if _is_env_file(name):
        return "env-file"
    if _is_tfvars_file(name):
        return "tfvars-file"
    if _is_secret_name(name):
        return "secret-name"
    return None


def select_source_files(
    paths: Iterable[str],
    contents: Mapping[str, str] | None = None,
) -> SourceSelection:
    """Split repository-relative paths into the ones a sanitized workspace may include and the excluded ones.

    `contents` maps a path to its text for the content check. A path without text is not content-checked, so pass the
    text of every text file you want scanned. Duplicates are merged. Both outputs are sorted, so the result is stable.
    """
    text_by_path = contents or {}
    included: set[str] = set()
    excluded: dict[str, Exclusion] = {}
    for path in sorted(set(paths)):
        if _unsafe(path):
            excluded[path] = Exclusion(path, "unsafe-path")
            continue
        reason = _name_reason(path)
        if reason is not None:
            excluded[path] = Exclusion(path, reason)
            continue
        text = text_by_path.get(path)
        rules = secret_rules_in(text) if text is not None else ()
        if rules:
            excluded[path] = Exclusion(path, "secret-content", rules)
            continue
        included.add(path)
    return SourceSelection(
        included=tuple(sorted(included)),
        excluded=tuple(excluded[path] for path in sorted(excluded)),
    )
