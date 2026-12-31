"""Request branch naming, idempotency and base verification for the local request branch (F.11).

Pure functions. The caller passes the values it has read (the recorded base commit, the current base commit, the
existing branch record). Nothing here runs git, starts a process or touches a repository.

Rules:
- The branch is always `req/<request_code>`. A code that does not match the strict pattern is refused.
- The content fingerprint is SHA-256 over the normalized diff text. The same tree gives the same fingerprint, so a
  rerun reuses the existing commit and creates no duplicate.
- An existing branch with a different fingerprint is a conflict. It is reported and never overwritten.
- The base commit recorded at claim must equal the current base commit, otherwise the request is refused with
  `base_moved`.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

BRANCH_PREFIX = "req/"  # legacy name, kept for requests claimed before feature branches
FEATURE_PREFIX = "feature/"
# Task text in a feature branch name: lowercase letters and digits, words joined by dashes, at most 40 characters.
TASK_SLUG_MAX = 40
# Same shape as the request codes the platform issues: `req-` followed by 8 lowercase hex digits.
REQUEST_CODE_PATTERN = re.compile(r"req-[0-9a-f]{8}")
# Full lowercase hex commit id (SHA-1 repositories). SHA-256 repositories are not supported in this stage.
COMMIT_SHA_PATTERN = re.compile(r"[0-9a-f]{40}")
FINGERPRINT_PATTERN = re.compile(r"[0-9a-f]{64}")
# The only branch names the platform writes: the legacy name or a feature name built by feature_branch_name.
BRANCH_PATTERN = re.compile(
    r"req/(?P<legacy>req-[0-9a-f]{8})|feature/\d{4}-\d{2}-\d{2}-(?P<feature>req-[0-9a-f]{8})-[a-z0-9]+(?:-[a-z0-9]+)*"
)

REASON_INVALID_CODE = "invalid_request_code"
REASON_INVALID_SHA = "invalid_commit_sha"
REASON_INVALID_FINGERPRINT = "invalid_fingerprint"
REASON_EMPTY_DIFF = "empty_diff"
REASON_BASE_MOVED = "base_moved"
REASON_CONTENT_DIFFERS = "content_differs"
REASON_INVALID_BRANCH = "invalid_branch"


class BranchNamingError(ValueError):
    """A refusal. `reason` is a short code only; it never contains the rejected input."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class BranchAction(StrEnum):
    """The only three outcomes. There is no overwrite or force outcome by design."""

    CREATE = "create"
    REUSE = "reuse"
    CONFLICT = "conflict"


@dataclass(frozen=True)
class ExistingBranch:
    """The record of an existing `req/<code>` branch: its tip commit and the fingerprint of the content it holds."""

    commit_sha: str
    content_fingerprint: str


@dataclass(frozen=True)
class BranchDecision:
    action: BranchAction
    branch_name: str
    # Set only for REUSE: the existing commit to keep. Never set for CREATE or CONFLICT.
    commit_sha: str | None = None
    # Set only for CONFLICT: a short code for the report.
    reason: str | None = None


def request_branch_name(request_code: str) -> str:
    """Return the legacy `req/<request_code>`. Refuses any code that does not match the strict pattern."""
    if REQUEST_CODE_PATTERN.fullmatch(request_code) is None:
        raise BranchNamingError(REASON_INVALID_CODE)
    return f"{BRANCH_PREFIX}{request_code}"


def task_slug(summary: str) -> str:
    """The task text as a branch-safe slug: `Add subnet (dev)` -> `add-subnet-dev`. Never empty."""
    words = re.sub(r"[^a-z0-9]+", "-", summary.lower()).strip("-")
    slug = words[:TASK_SLUG_MAX].rstrip("-")
    return slug or "change"


def feature_branch_name(request_code: str, created_on: date, summary: str) -> str:
    """Return `feature/YYYY-MM-DD-<request_code>-<task-slug>`, the name decided once at claim and reused by retries."""
    if REQUEST_CODE_PATTERN.fullmatch(request_code) is None:
        raise BranchNamingError(REASON_INVALID_CODE)
    return f"{FEATURE_PREFIX}{created_on.isoformat()}-{request_code}-{task_slug(summary)}"


def normalize_diff(diff_text: str) -> str:
    """Normalize the diff text used for the fingerprint.

    Line endings become LF, trailing blank lines are removed, and exactly one final newline is kept. Other
    characters, including spaces inside lines, are left as they are.
    """
    text = diff_text.replace("\r\n", "\n").replace("\r", "\n").rstrip("\n")
    if not text.strip():
        raise BranchNamingError(REASON_EMPTY_DIFF)
    return f"{text}\n"


def content_fingerprint(diff_text: str) -> str:
    """Lowercase hex SHA-256 over the normalized diff text (UTF-8)."""
    return hashlib.sha256(normalize_diff(diff_text).encode("utf-8")).hexdigest()


def resolve_request_branch(request_code: str, branch: str | None = None) -> str:
    """The request's branch: the stored feature branch when given (it must belong to this request), else legacy."""
    if branch is None:
        return request_branch_name(request_code)
    found = BRANCH_PATTERN.fullmatch(branch)
    owner = None if found is None else (found.group("legacy") or found.group("feature"))
    if owner != request_code:
        raise BranchNamingError(REASON_INVALID_BRANCH)
    return branch


def decide_branch(
    request_code: str, fingerprint: str, existing: ExistingBranch | None, branch: str | None = None
) -> BranchDecision:
    """Decide what to do with `req/<request_code>` for a commit with the given content fingerprint.

    - No existing branch: CREATE.
    - Existing branch with the same fingerprint: REUSE, keeping the existing commit (no new commit).
    - Existing branch with a different fingerprint: CONFLICT. The branch is not touched.
    """
    branch = resolve_request_branch(request_code, branch)
    _require_fingerprint(fingerprint)
    if existing is None:
        return BranchDecision(action=BranchAction.CREATE, branch_name=branch)
    _require_sha(existing.commit_sha)
    _require_fingerprint(existing.content_fingerprint)
    if existing.content_fingerprint == fingerprint:
        return BranchDecision(action=BranchAction.REUSE, branch_name=branch, commit_sha=existing.commit_sha)
    return BranchDecision(action=BranchAction.CONFLICT, branch_name=branch, reason=REASON_CONTENT_DIFFERS)


def verify_base(recorded_base_sha: str, current_base_sha: str) -> None:
    """Refuse (`base_moved`) when the base commit recorded at claim is not the current base commit.

    Only the comparison is done here. Re-applying the patch on a moved base is a separate decision for the caller.
    """
    _require_sha(recorded_base_sha)
    _require_sha(current_base_sha)
    if recorded_base_sha != current_base_sha:
        raise BranchNamingError(REASON_BASE_MOVED)


def _require_sha(value: str) -> None:
    if COMMIT_SHA_PATTERN.fullmatch(value) is None:
        raise BranchNamingError(REASON_INVALID_SHA)


def _require_fingerprint(value: str) -> None:
    if FINGERPRINT_PATTERN.fullmatch(value) is None:
        raise BranchNamingError(REASON_INVALID_FINGERPRINT)
