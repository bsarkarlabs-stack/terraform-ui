"""Local request-branch promotion (F05, master 17.14 step 4).

Exactly one `req/<code>` commit per accepted revision, in an isolated bare fixture repository. The commit itself is
made by the existing local source adapter (app/integrations/source_hosts.py: file protocol only, never forced, the
base branch is never written). This module adds what surrounds it:

- the validation must have passed for this exact patch digest and base;
- one advisory lock per repository and request;
- recovery: an existing branch that already holds exactly this revision is recorded and reused, also when the base
  has moved since, or when the process died between the commit and the record;
- the platform repository, or any non-bare repository, is refused. There is no remote push.
"""

from __future__ import annotations

import hashlib
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Protocol

from sqlalchemy import Engine, text

from app.domain.branch_naming import BranchNamingError, request_branch_name
from app.integrations.source_hosts import SourceHostConfig, SourceHostError, build_source_adapter
from app.services.validation import PASSED, GitError, ValidationOutcome, candidate_tree, git

# Files that only the platform's own repository holds. A base that contains one is never a promotion target.
PLATFORM_MARKERS: Final = ("api/app/services/local_promotion.py", "OWNER_AUTHORITY.md")
Lock = Callable[[str], AbstractContextManager[None]]


class PromotionError(RuntimeError):
    """A refusal. `reason` is a short code only."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class PromotionStore(Protocol):
    def may_commit(self, request_id: str, diff_sha256: str, base_sha: str) -> bool:
        """True only while this diff is the latest revision, passed on this base, and may still be committed."""
        ...

    def record_commit(self, request_id: str, diff_sha256: str, base_sha: str, branch: str, commit_sha: str) -> None:
        """Idempotent: a second call for the same revision with the same commit does nothing."""
        ...


@dataclass(frozen=True)
class Promotion:
    branch: str
    commit_sha: str
    reused: bool


_thread_locks: dict[str, threading.Lock] = {}
_registry_lock = threading.Lock()


@contextmanager
def process_lock(key: str) -> Iterator[None]:
    """Lock inside one process. Use postgres_lock when more than one process can promote."""
    with _registry_lock:
        lock = _thread_locks.setdefault(key, threading.Lock())
    with lock:
        yield


def postgres_lock(engine: Engine, wait_seconds: float = 60.0) -> Lock:
    """A PostgreSQL session advisory lock with a bounded wait. It is released if the process dies."""

    @contextmanager
    def lock(key: str) -> Iterator[None]:
        number = int.from_bytes(hashlib.sha256(key.encode()).digest()[:8], "big", signed=True)
        deadline = time.monotonic() + wait_seconds
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            while not conn.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": number}).scalar():
                if time.monotonic() >= deadline:
                    raise PromotionError("promotion_busy")
                time.sleep(0.1)
            try:
                yield
            finally:
                conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": number})

    return lock


def ensure_fixture_repo(source: Path, destination: Path, base_branch: str) -> Path:
    """The isolated bare repository that receives request branches, with the source's base branch brought up to date.

    Only `source` is read. A rewritten source branch is refused, never forced.
    """
    try:
        if not (destination / "HEAD").is_file():
            destination.parent.mkdir(parents=True, exist_ok=True)
            args = ["clone", "--quiet", "--bare", "--no-local", "--", str(source), str(destination)]
            git(args, cwd=destination.parent)
            git(["remote", "remove", "origin"], cwd=destination)
        else:
            ref = f"refs/heads/{base_branch}"
            git(["fetch", "--quiet", "--no-tags", "--", str(source), f"{ref}:{ref}"], cwd=destination)
    except GitError as exc:
        raise PromotionError("fixture_repository_unavailable") from exc
    return destination


class LocalPromoter:
    def __init__(
        self,
        config: SourceHostConfig,
        store: PromotionStore,
        *,
        lock: Lock = process_lock,
    ) -> None:
        self._adapter = build_source_adapter(config)  # refuses a URL, an SSH address and a missing repository
        self._repo = Path(config.remote_path)
        self._store = store
        self._lock = lock

    def promote(
        self,
        request_id: str,
        patch: str,
        base_branch: str,
        base_sha: str,
        validation: ValidationOutcome,
    ) -> Promotion:
        try:
            branch = request_branch_name(request_id)
        except BranchNamingError as exc:
            raise PromotionError(exc.reason) from exc
        digest = hashlib.sha256(patch.encode("utf-8")).hexdigest()
        if validation.status != PASSED:
            raise PromotionError("not_validated")
        if digest != validation.diff_sha256:
            raise PromotionError("diff_digest_mismatch")
        if base_sha != validation.base_sha:
            raise PromotionError("base_moved")

        with self._lock(f"sbe-promote:{self._repo}:{branch}"):
            # Asked before any git write: a stale or unrecorded result must leave no branch behind.
            if not self._store.may_commit(request_id, digest, base_sha):
                raise PromotionError("not_validated")
            try:
                self._refuse_platform_repo(base_sha)
                # A writer that died can leave this ref's lock file. We hold the advisory lock, so it is stale.
                (self._repo / "refs" / "heads" / f"{branch}.lock").unlink(missing_ok=True)
                promotion = self._recovered(branch, base_sha, patch)
                if promotion is None:
                    result = self._adapter.publish_request_branch(request_id, patch, base_branch, base_sha)
                    promotion = Promotion(result.branch, result.commit_sha, result.reused)
            except (SourceHostError, BranchNamingError) as exc:
                raise PromotionError(exc.reason) from exc
            except (GitError, OSError) as exc:
                raise PromotionError("git_failed") from exc
            self._store.record_commit(request_id, digest, base_sha, promotion.branch, promotion.commit_sha)
        return promotion

    def _refuse_platform_repo(self, base_sha: str) -> None:
        if git(["rev-parse", "--is-bare-repository"], cwd=self._repo).strip() != b"true":
            raise PromotionError("not_isolated_repository")
        try:
            names = git(["ls-tree", "-r", "--name-only", "--full-tree", base_sha], cwd=self._repo)
        except GitError as exc:
            raise PromotionError("base_moved") from exc
        if set(PLATFORM_MARKERS) & set(names.decode("utf-8", "replace").split("\n")):
            raise PromotionError("platform_repository")

    def _recovered(self, branch: str, base_sha: str, patch: str) -> Promotion | None:
        """The existing commit when the branch already holds this revision; a conflict when it holds another."""
        listed = git(["for-each-ref", "--format=%(objectname)", f"refs/heads/{branch}"], cwd=self._repo)
        commit = listed.decode().strip()
        if not commit:
            return None
        parent_tree = git(["rev-parse", f"{commit}^", f"{commit}^{{tree}}"], cwd=self._repo).decode().split()
        with candidate_tree(self._repo, base_sha, patch) as candidate:
            if parent_tree != [base_sha, candidate.tree]:
                raise PromotionError("content_differs")
        return Promotion(branch, commit, reused=True)
