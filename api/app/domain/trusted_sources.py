"""Trusted sources and locked versions (F.7). Pure rules: no file reads, no subprocess, no network.

The caller supplies what it has already read: provider declarations, provider block names, module calls,
the repository file list and the lock file text. The module returns explicit refusals with reason codes.

Refusal subjects are block names, stack directories and reason codes only. A module source, a version
constraint, a provider block body or any other expression text is never echoed, because a source can carry
credentials. A name or path that does not fit a strict pattern is replaced by a fixed placeholder.

Owner decisions (29 Dec 2026): `.terraform.lock.hcl` is required in each applicable root stack, and Cursor never
creates, modifies or deletes it. The protection against changes to the lock file is F.1, not this module.
"""

from __future__ import annotations

import posixpath
import re
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

AWS_PROVIDER_SOURCE = "registry.terraform.io/hashicorp/aws"
AWS_PROVIDER_LOCAL_NAME = "aws"
LOCK_FILE_NAME = ".terraform.lock.hcl"

_INVALID_SUBJECT = "<invalid-name>"
_NAME_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,63}")
_PATH_PATTERN = re.compile(r"[A-Za-z0-9._/-]{1,256}")
_EXACT_VERSION = re.compile(r"\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?")
# A bare version or a version with a single leading "=" is exact. Any range operator is not.
_EXACT_CONSTRAINT = re.compile(r"(?:=\s*)?(\S+)")
_LOCK_PROVIDER_BLOCK = re.compile(r'^provider\s+"([^"]+)"\s*\{(.*?)^\}', re.MULTILINE | re.DOTALL)
_LOCK_VERSION = re.compile(r'^\s*version\s*=\s*"([^"]*)"', re.MULTILINE)
_LOCK_HASHES = re.compile(r"hashes\s*=\s*\[(.*?)\]", re.DOTALL)
_LOCK_HASH_ENTRY = re.compile(r'"((?:h1|zh):[A-Za-z0-9+/=_-]+)"')


class RefusalReason(StrEnum):
    PROVIDER_BLOCK_NOT_ALLOWED = "provider-block-not-allowed"
    PROVIDER_NOT_ALLOWED = "provider-not-allowed"
    PROVIDER_VERSION_NOT_PINNED = "provider-version-not-pinned"
    MODULE_SOURCE_NOT_ALLOWED = "module-source-not-allowed"
    MODULE_SOURCE_OUTSIDE_REPO = "module-source-outside-repo"
    LOCK_FILE_MISSING = "lock-file-missing"
    LOCK_PROVIDER_MISSING = "lock-provider-missing"
    LOCK_PROVIDER_DUPLICATE = "lock-provider-duplicate"
    LOCK_PROVIDER_NOT_ALLOWED = "lock-provider-not-allowed"
    LOCK_VERSION_MISMATCH = "lock-version-mismatch"
    LOCK_HASH_MISSING = "lock-hash-missing"
    LOCK_HASH_MISMATCH = "lock-hash-mismatch"


@dataclass(frozen=True)
class PinnedProvider:
    """The one provider the platform allows. The version is an input: the module never chooses it.

    `expected_hash`, when given, must appear in the lock file's hash list for the pinned provider.
    """

    version: str
    source: str = AWS_PROVIDER_SOURCE
    local_name: str = AWS_PROVIDER_LOCAL_NAME
    expected_hash: str | None = None

    def __post_init__(self) -> None:
        if _EXACT_VERSION.fullmatch(self.version) is None:
            raise ValueError("the pinned provider version must be an exact version such as 5.1.0")


@dataclass(frozen=True)
class ProviderDeclaration:
    """One entry of a `required_providers` block. `source` and `version` are None when absent."""

    local_name: str
    source: str | None
    version: str | None


@dataclass(frozen=True)
class ModuleCall:
    """One `module` block. `stack_dir` is the repository-relative directory of the file that holds it."""

    name: str
    stack_dir: str
    source: str


@dataclass(frozen=True)
class Refusal:
    reason: RefusalReason
    subject: str


@dataclass(frozen=True)
class TrustResult:
    refusals: tuple[Refusal, ...] = ()

    @property
    def allowed(self) -> bool:
        return not self.refusals


def combine(*results: TrustResult) -> TrustResult:
    return TrustResult(tuple(refusal for result in results for refusal in result.refusals))


def check_providers(
    declarations: Iterable[ProviderDeclaration],
    provider_block_names: Iterable[str],
    pinned: PinnedProvider,
) -> TrustResult:
    """F7-1. Only the pinned provider, at the exact pinned version, is allowed.

    A `provider` block is refused unless its name is the pinned local name (the task says "any other provider
    block is refused"). Note: F.1's deny-list also names provider blocks; see the open decision in the report.
    """
    refusals: list[Refusal] = []
    for name in sorted(set(provider_block_names)):
        if name != pinned.local_name:
            refusals.append(Refusal(RefusalReason.PROVIDER_BLOCK_NOT_ALLOWED, _name_subject(name)))
    for declaration in declarations:
        subject = _name_subject(declaration.local_name)
        if declaration.local_name != pinned.local_name or declaration.source != pinned.source:
            refusals.append(Refusal(RefusalReason.PROVIDER_NOT_ALLOWED, subject))
        elif declaration.version is None or _exact_version(declaration.version) != pinned.version:
            refusals.append(Refusal(RefusalReason.PROVIDER_VERSION_NOT_PINNED, subject))
    return TrustResult(tuple(refusals))


def check_module_sources(calls: Iterable[ModuleCall], allowlist: frozenset[str] = frozenset()) -> TrustResult:
    """F7-2. A module source is a local path that stays inside the repository, or an exact allowlist entry."""
    refusals: list[Refusal] = []
    for call in calls:
        subject = _module_subject(call)
        if not _is_local_source(call.source):
            if call.source not in allowlist:
                refusals.append(Refusal(RefusalReason.MODULE_SOURCE_NOT_ALLOWED, subject))
            continue
        if "\\" in call.source:
            refusals.append(Refusal(RefusalReason.MODULE_SOURCE_NOT_ALLOWED, subject))
        elif _local_target(call.stack_dir, call.source) is None:
            refusals.append(Refusal(RefusalReason.MODULE_SOURCE_OUTSIDE_REPO, subject))
    return TrustResult(tuple(refusals))


def root_stacks(files: Iterable[str], calls: Iterable[ModuleCall]) -> frozenset[str]:
    """Directories that hold `.tf` files and are not used as a local module by another block.

    A module directory has no lock file of its own, so it is not a root stack.
    """
    tf_dirs = {_dir_of(path) for path in map(_normalize, files) if path.endswith(".tf")}
    module_dirs: set[str] = set()
    for call in calls:
        if _is_local_source(call.source) and "\\" not in call.source:
            target = _local_target(call.stack_dir, call.source)
            if target is not None:
                module_dirs.add(target)
    return frozenset(tf_dirs - module_dirs)


def check_lock_presence(files: Iterable[str], calls: Iterable[ModuleCall]) -> TrustResult:
    """F7-3, presence only. Each applicable root stack must contain its own `.terraform.lock.hcl`."""
    present = {_normalize(path) for path in files}
    refusals = [
        Refusal(RefusalReason.LOCK_FILE_MISSING, _path_subject(stack))
        for stack in sorted(root_stacks(present, calls))
        if _join(stack, LOCK_FILE_NAME) not in present
    ]
    return TrustResult(tuple(refusals))


def check_lock_content(lock_text: str, pinned: PinnedProvider) -> TrustResult:
    """F7-3, content. The lock file must record exactly one block for the pinned provider, at the pinned version,
    with at least one hash (and the expected hash when one is given). Any other provider in the lock is refused.
    """
    blocks = _LOCK_PROVIDER_BLOCK.findall(lock_text)
    refusals: list[Refusal] = []
    for source, _ in blocks:
        if source != pinned.source:
            refusals.append(Refusal(RefusalReason.LOCK_PROVIDER_NOT_ALLOWED, _path_subject(source)))
    matches = [body for source, body in blocks if source == pinned.source]
    if not matches:
        refusals.append(Refusal(RefusalReason.LOCK_PROVIDER_MISSING, pinned.source))
    elif len(matches) > 1:
        refusals.append(Refusal(RefusalReason.LOCK_PROVIDER_DUPLICATE, pinned.source))
    else:
        refusals.extend(_check_lock_block(matches[0], pinned))
    return TrustResult(tuple(refusals))


def _check_lock_block(body: str, pinned: PinnedProvider) -> list[Refusal]:
    refusals: list[Refusal] = []
    version = _LOCK_VERSION.search(body)
    if version is None or version.group(1) != pinned.version:
        refusals.append(Refusal(RefusalReason.LOCK_VERSION_MISMATCH, pinned.source))
    hashes_match = _LOCK_HASHES.search(body)
    entries = _LOCK_HASH_ENTRY.findall(hashes_match.group(1)) if hashes_match is not None else []
    if not entries:
        refusals.append(Refusal(RefusalReason.LOCK_HASH_MISSING, pinned.source))
    elif pinned.expected_hash is not None and pinned.expected_hash not in entries:
        refusals.append(Refusal(RefusalReason.LOCK_HASH_MISMATCH, pinned.source))
    return refusals


def _exact_version(constraint: str) -> str | None:
    match = _EXACT_CONSTRAINT.fullmatch(constraint.strip())
    return match.group(1) if match is not None else None


def _is_local_source(source: str) -> bool:
    return source.startswith(("./", "../"))


def _local_target(stack_dir: str, source: str) -> str | None:
    """Repository-relative target of a local module source, or None when it leaves the repository."""
    joined = posixpath.normpath(posixpath.join(_normalize(stack_dir), source))
    if joined == ".." or joined.startswith("../") or posixpath.isabs(joined):
        return None
    return joined


def _module_subject(call: ModuleCall) -> str:
    return f"{_path_subject(call.stack_dir)}:module.{_name_subject(call.name)}"


def _name_subject(name: str) -> str:
    return name if _NAME_PATTERN.fullmatch(name) is not None else _INVALID_SUBJECT


def _path_subject(path: str) -> str:
    return path if _PATH_PATTERN.fullmatch(path) is not None else _INVALID_SUBJECT


def _normalize(path: str) -> str:
    return posixpath.normpath(path) if path else "."


def _dir_of(path: str) -> str:
    return posixpath.dirname(path) or "."


def _join(directory: str, name: str) -> str:
    return _normalize(posixpath.join(directory, name))
