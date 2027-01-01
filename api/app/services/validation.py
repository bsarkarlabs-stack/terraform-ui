"""Stage F validation orchestration (F01, F03, F04 wiring; master 17.14, D-020).

Order: pre-init checks on the stored patch, then one job folder for the offline validator container, then its
typed result, then bounded feedback. A rejected input never reaches the validator: no job folder is written.

The pre-init checks also run inside submit_code_diff (early_findings), so the agent can correct its change under the
lease it still holds. The full run repeats them: the early check never replaces it and never grants a pass.

The candidate tree is built in a temporary bare clone with a private index. Nothing is checked out, so a symlink
or other special file in a patch is never created on disk. The API has no Docker socket. It only writes the job
folder on the work volume and reads the result that validator/worker.sh writes.

A tool error, a missing tool or a timeout is `unavailable`. It is never a pass.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import posixpath
import re
import shutil
import subprocess
import tempfile
import time
import uuid
from collections import Counter
from collections.abc import Collection, Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Any, Final, Protocol

import hcl2
from sqlalchemy import Connection, Engine, NullPool, create_engine, func, insert, select, text
from sqlalchemy.exc import OperationalError, SQLAlchemyError

from app.db.schema import code_revisions, leases, platform_events, requests, validation_results
from app.domain.iac_lint_scan import (
    CHECK_TFLINT,
    CHECK_TRIVY,
    ScannerFinding,
    blocking_findings,
    build_snapshot,
)
from app.domain.iac_static_checks import ChangedFile, check_stack_files
from app.domain.leases import LeaseError
from app.domain.request_state import RequestState
from app.domain.stack_detection import StackDetection, detect_stack
from app.domain.trusted_sources import PinnedProvider, ProviderDeclaration, check_providers
from app.domain.validation_feedback import ValidationFeedback, sanitize_findings
from app.domain.validation_retry import RetryOutcome, decide_retry
from app.integrations.git_trust import canonical_trusted_paths, claim_git_config
from app.integrations.source_hosts import NO_EXEC_OPTIONS, git_env
from app.services.audit import record as audit_record

PASSED: Final = "passed"
FAILED: Final = "failed"
UNAVAILABLE: Final = "unavailable"
# Validator exit code for "a required dependency is not in the prepared offline set" (exit 1 is findings, 3 and 4 are
# tool and source problems, 5 is a rejected source). Agreed with the validator owner; see docs/ for the interface.
DEPENDENCY_NOT_PREPARED_EXIT: Final = 6

PINNED_PROVIDER: Final = PinnedProvider(version="5.100.0")  # the only provider in the validator mirror
MAX_PATCH_BYTES: Final = 200 * 1024
MAX_CHANGED: Final = 50
MAX_OUTPUT_BYTES: Final = 1024 * 1024
MAX_ERRORS_BYTES: Final = 8000  # validation_results.errors is limited to 8192 bytes
# The only folder the validator container may mount. It never sees the request clones or the diffs.
JOBS_DIR: Final = "_validation"
# A run may wait this long for another run on the same stack. After that it is unavailable, never a pass.
RUN_LOCK_WAIT_SECONDS: Final = 3600.0
# Refusals the agent cannot correct in the workspace it holds. The full run reports them after the submit.
_NOT_CORRECTABLE: Final = frozenset({"diff-digest-mismatch", "base-not-authorized", "base-moved"})

_SHA = re.compile(r"[0-9a-f]{40}")
_BRANCH = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,100}")
_REQUEST_ID = re.compile(r"req-[a-z0-9][a-z0-9-]{0,58}")
_PHASE = re.compile(r"^== (fmt|tflint|trivy|init|validate): exit (\d+)\s*$", re.MULTILINE)
_REQUIRED_PHASES = ("fmt", "tflint", "trivy", "init", "validate")
_BLOCK = re.compile(r'^\s*(resource|data)\s+"([^"]+)"\s+"([^"]+)"')

_log = logging.getLogger(__name__)


class ValidationStore(Protocol):
    """Persistence, supplied by the lifecycle layer."""

    def failed_attempts(self, request_id: str) -> int:
        """Number of recorded runs with status `failed` for this request."""
        ...

    def record(self, request_id: str, outcome: ValidationOutcome) -> bool | None:
        """False: the result is stale or refused and was not stored. Nothing may be committed for it."""
        ...


@dataclass(frozen=True)
class ValidationInput:
    request_id: str
    source_repo: Path  # the authorized local source, read only
    base_branch: str
    base_sha: str  # recorded at claim
    patch: str  # exactly the stored diff
    diff_sha256: str  # recorded at submit
    stack_dir: str  # "." or a relative folder
    feature_branch: str | None = None  # the request's branch from its first claim; None for legacy requests


@dataclass(frozen=True)
class ValidationOutcome:
    status: str  # passed | failed | unavailable
    stage: str  # pre_init | checks | retry_limit
    feedback: ValidationFeedback
    attempt: int
    terminal: bool  # the retry limit is reached; no further submission is validated
    base_sha: str
    diff_sha256: str
    mode: str = "real"
    recorded: bool = True  # False: the store ignored the result

    @property
    def next_state(self) -> RequestState | None:
        """The state the caller should move a CodeReady request to. None: keep the state."""
        if self.status == PASSED:
            return RequestState.VALIDATED
        return RequestState.NEEDS_CORRECTION if self.status == FAILED else None

    def errors(self) -> list[dict[str, Any]]:
        """The findings as JSON, cut to fit the errors column."""
        kept: list[dict[str, Any]] = []
        for finding in self.feedback.findings:
            item = finding.model_dump(exclude_none=True)
            if len(json.dumps([*kept, item])) > MAX_ERRORS_BYTES:
                break
            kept.append(item)
        return kept


class GitError(RuntimeError):
    pass


def git(args: list[str], *, cwd: Path, index: Path | None = None) -> bytes:
    """git with a list of arguments, no program execution from a repository, and no secret in its environment.

    The system configuration stays: the API image lists the root-owned source mount as safe.directory there.
    """
    env = git_env()
    if index is not None:
        env["GIT_INDEX_FILE"] = str(index)
    options = [*NO_EXEC_OPTIONS, "-c", "core.quotepath=false"]
    try:
        done = subprocess.run(  # noqa: S603 - list arguments, no shell
            ["git", *options, *args],  # noqa: S607 - git is found on PATH by design
            cwd=cwd,
            env=env,
            capture_output=True,
            timeout=120,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise GitError("git could not run") from exc
    if done.returncode != 0:
        # git's own first line goes to the error (server log only, never to the customer finding). It names the
        # refusal (for example ownership or a missing ref) and carries no file contents.
        detail = done.stderr.decode("utf-8", "replace").strip().splitlines()[:1]
        raise GitError(f"git {args[0]} failed: {detail[0][:200] if detail else 'no message'}")
    return done.stdout


@dataclass(frozen=True)
class Candidate:
    repo: Path  # temporary bare clone
    tree: str
    changes: tuple[tuple[str, str, str], ...]  # (status, new mode, path)


@contextmanager
def candidate_tree(source: Path, base_sha: str, patch: str) -> Iterator[Candidate]:
    """Base plus patch as a git tree, without any checkout. Raises GitError when the patch does not apply."""
    with tempfile.TemporaryDirectory(prefix="sbe-candidate-") as folder:
        root = Path(folder)
        repo = root / "repo.git"
        git(["clone", "--quiet", "--bare", "--no-local", "--", str(source), str(repo)], cwd=root)
        index = root / "index"
        patch_file = root / "request.patch"
        patch_file.write_bytes(patch.encode("utf-8"))
        git(["read-tree", base_sha], cwd=repo, index=index)
        git(["apply", "--cached", "--binary", "--whitespace=nowarn", str(patch_file)], cwd=repo, index=index)
        tree = git(["write-tree"], cwd=repo, index=index).decode().strip()
        raw = git(
            ["diff-tree", "-r", "-z", "--no-renames", "--no-ext-diff", "--no-textconv", base_sha, tree], cwd=repo
        ).decode("utf-8", "replace")
        parts = raw.split("\0")
        changes = []
        for meta, path in zip(parts[0::2], parts[1::2], strict=False):
            fields = meta.lstrip(":").split(" ")
            changes.append((fields[4], fields[1], path))
        yield Candidate(repo, tree, tuple(changes))


def build_outcome(
    request: ValidationInput,
    status: str,
    stage: str,
    findings: list[dict[str, Any]],
    *,
    attempt: int,
    max_attempts: int,
    mode: str = "real",
) -> ValidationOutcome:
    terminal = (
        status == FAILED and decide_retry(attempts=attempt, max_attempts=max_attempts).outcome is RetryOutcome.FAILED
    )
    retryable = status != PASSED and not terminal
    raw = [{**finding, "retryable": retryable} for finding in findings]
    return ValidationOutcome(
        status=status,
        stage=stage,
        feedback=sanitize_findings(raw),
        attempt=attempt,
        terminal=terminal,
        base_sha=request.base_sha,
        diff_sha256=request.diff_sha256,
        mode=mode,
    )


def early_findings(request: ValidationInput, changed: Collection[str]) -> list[dict[str, Any]]:
    """Pre-init findings the agent caused and can correct in place. Empty is not a pass: the full run still decides.

    A finding is left to the full run when it is not the agent's: the base moved, an unchanged file is at fault, the
    base was never a valid root stack, or the same path and rule already had that finding on the base. Raises GitError
    or OSError when the check cannot run.
    """
    with ValidationService.pre_init(request) as (findings, _sides):
        pass
    if not findings or any(item["rule_id"] in _NOT_CORRECTABLE for item in findings):
        return []
    own = {*changed, _shown(request.stack_dir)}
    if any(item["path"] not in own for item in findings):
        return []
    base = _detect(Candidate(request.source_repo, request.base_sha, ()), request.base_sha, request.stack_dir)
    if not (base.ok and base.stack == request.stack_dir):
        return []
    return _agent_static_findings(request, findings)


def unavailable_outcome(request: ValidationInput, max_attempts: int) -> ValidationOutcome:
    finding = _finding("validation_unavailable", "validator-unavailable", request.stack_dir)
    return build_outcome(request, UNAVAILABLE, "checks", [finding], attempt=1, max_attempts=max_attempts)


class RunBusy(RuntimeError):
    """Another run held the stack for the whole wait."""


@contextmanager
def stack_run_lock(
    engine: Engine, request_id: str, stack_dir: str, wait_seconds: float = RUN_LOCK_WAIT_SECONDS
) -> Iterator[None]:
    """F10-3: one validator run at a time per project, target and stack, across API processes.

    A PostgreSQL session advisory lock on its own connection, outside the pool: a run lasts minutes and must not take
    the connections of the API. PostgreSQL releases it when the connection or the process ends.
    """
    with engine.connect() as conn:
        row = conn.execute(
            select(requests.c.project_id, requests.c.target_id).where(requests.c.code == request_id)
        ).one()
    key = f"sbe-validate:{row.project_id}:{row.target_id}:{posixpath.normpath(stack_dir)}"
    number = int.from_bytes(hashlib.sha256(key.encode()).digest()[:8], "big", signed=True)
    own = create_engine(engine.url, poolclass=NullPool, isolation_level="AUTOCOMMIT")
    with own.connect() as conn:
        try:
            wait_ms = str(max(1, int(wait_seconds * 1000)))  # 0 would mean no limit
            conn.execute(text("SELECT set_config('lock_timeout', :ms, false)"), {"ms": wait_ms})
            conn.execute(text("SELECT pg_advisory_lock(:k)"), {"k": number})
        except OperationalError as exc:
            if getattr(exc.orig, "sqlstate", None) == "55P03":  # lock_not_available
                raise RunBusy("another validation run holds this stack") from exc
            raise
        try:
            yield
        finally:
            with suppress(SQLAlchemyError):  # a lost connection has already released the lock
                conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": number})


class SubmissionLedger(Protocol):
    """What the submit rule needs to know about earlier runs of a request. The rule itself is in RequestQueue."""

    def failed_runs(self, request_id: str) -> int: ...

    def last_run_at(self, request_id: str) -> datetime | None: ...

    def revision_sequence(self, request_id: str, diff_sha256: str) -> int:
        """Sequence of the stored revision. The same patch again is the same revision."""
        ...

    def record_failed(self, request_id: str, token_digest: str, outcome: ValidationOutcome, now: datetime) -> None:
        """Record a failed early check of a request that stays claimed. LeaseError for a stale lease: nothing stored."""
        ...


class MemoryLedger:
    """For the in-memory store (local or test only). Lost on restart, like that store."""

    def __init__(self) -> None:
        self._runs: dict[str, list[datetime]] = {}
        self._revisions: dict[str, list[str]] = {}

    def failed_runs(self, request_id: str) -> int:
        return len(self._runs.get(request_id, []))

    def last_run_at(self, request_id: str) -> datetime | None:
        return max(self._runs.get(request_id, []), default=None)

    def revision_sequence(self, request_id: str, diff_sha256: str) -> int:
        revisions = self._revisions.setdefault(request_id, [])
        if not revisions or revisions[-1] != diff_sha256:
            revisions.append(diff_sha256)
        return len(revisions)

    def record_failed(self, request_id: str, token_digest: str, outcome: ValidationOutcome, now: datetime) -> None:
        self._runs.setdefault(request_id, []).append(now)


class PostgresLedger:
    """Reads the rows that the full validation run writes too, so both count against one limit."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def failed_runs(self, request_id: str) -> int:
        with self._engine.connect() as conn:
            return int(
                conn.execute(
                    select(func.count())
                    .select_from(validation_results.join(requests, requests.c.id == validation_results.c.request_id))
                    .where(requests.c.code == request_id, validation_results.c.status == FAILED)
                ).scalar_one()
            )

    def last_run_at(self, request_id: str) -> datetime | None:
        with self._engine.connect() as conn:
            found: datetime | None = conn.execute(
                select(func.max(validation_results.c.created_at))
                .select_from(validation_results.join(requests, requests.c.id == validation_results.c.request_id))
                .where(requests.c.code == request_id)
            ).scalar_one()
        return found

    def revision_sequence(self, request_id: str, diff_sha256: str) -> int:
        with self._engine.connect() as conn:
            row_id = conn.execute(select(requests.c.id).where(requests.c.code == request_id)).scalar_one()
            latest = _latest_revision(conn, row_id)
        return 0 if latest is None else int(latest.sequence)

    def record_failed(self, request_id: str, token_digest: str, outcome: ValidationOutcome, now: datetime) -> None:
        with self._engine.begin() as conn:
            # The request row first, in the order the store uses, so no other claim can commit during the check.
            row = conn.execute(
                select(requests.c.id, requests.c.project_id, requests.c.state)
                .where(requests.c.code == request_id)
                .with_for_update()
            ).one()
            lease = conn.execute(
                select(leases.c.token_digest, leases.c.expires_at, leases.c.job_attempt_id, leases.c.agent_session_id)
                .where(leases.c.request_id == row.id, leases.c.released_at.is_(None))
                .with_for_update()
            ).first()
            revision = _latest_revision(conn, row.id)
            if (
                lease is None
                or not hmac.compare_digest(lease.token_digest, token_digest)
                or lease.expires_at <= now
                or row.state != RequestState.CLAIMED.value
                or revision is None
                or revision.diff_sha256 != outcome.diff_sha256
            ):
                raise LeaseError("Request changed while the agent was working. Claim it again.")
            conn.execute(
                insert(validation_results).values(
                    project_id=row.project_id,
                    request_id=row.id,
                    code_revision_id=revision.id,
                    diff_sha256=outcome.diff_sha256,
                    base_sha=outcome.base_sha,
                    status=outcome.status,
                    mode=outcome.mode,
                    errors=outcome.errors(),
                )
            )
            conn.execute(
                insert(platform_events).values(
                    project_id=row.project_id,
                    event_type="request.progress",
                    request_id=row.id,
                    agent_session_id=lease.agent_session_id,
                    job_attempt_id=lease.job_attempt_id,
                    actor_type="system",
                    actor_id="platform",
                    payload={"message": f"Validation {outcome.status}.", "percent": None},
                )
            )
            detail: dict[str, Any] = {"state": outcome.status, "count": outcome.attempt}
            if outcome.terminal:
                detail["reason"] = "retry_limit"
            audit_record(
                conn,
                project_id=row.project_id,
                actor_type="system",
                actor_id="platform",
                action="request.validate",
                outcome="allowed",
                target_type="request",
                target_id=str(row.id),
                request_id=row.id,
                detail=detail,
            )


def _latest_revision(conn: Connection, row_id: uuid.UUID) -> Any:
    return conn.execute(
        select(code_revisions.c.id, code_revisions.c.sequence, code_revisions.c.diff_sha256)
        .where(code_revisions.c.request_id == row_id)
        .order_by(code_revisions.c.sequence.desc())
        .limit(1)
    ).first()


class ValidationService:
    def __init__(
        self,
        work_root: Path,
        store: ValidationStore,
        *,
        max_attempts: int,
        wait_seconds: float = 900.0,
        poll_seconds: float = 0.5,
    ) -> None:
        self._jobs = work_root / JOBS_DIR
        self._store = store
        self._max_attempts = max_attempts
        self._wait = wait_seconds
        self._poll = poll_seconds

    def validate(self, request: ValidationInput) -> ValidationOutcome:
        if not _REQUEST_ID.fullmatch(request.request_id):
            raise ValueError("request id has an invalid format")
        prior = self._store.failed_attempts(request.request_id)
        attempt = prior + 1
        if decide_retry(attempts=prior, max_attempts=self._max_attempts).outcome is RetryOutcome.FAILED:
            limit = _finding("retry_limit", "validation-retry-limit", request.stack_dir)
            return self._outcome(request, FAILED, "retry_limit", [limit], prior)

        try:
            # Trust only this request's authorized source, for this run (same rule as the claim clone).
            with claim_git_config(None, canonical_trusted_paths(request.source_repo)):
                with self.pre_init(request) as (findings, sides):
                    if findings:
                        outcome = self._outcome(request, FAILED, "pre_init", findings, attempt)
                    else:
                        status, findings, mode = self._run(request, sides)
                        outcome = self._outcome(request, status, "checks", findings, attempt, mode)
        except (GitError, OSError) as exc:
            # The finding stays the same for the user. The log records the cause (type and a short message, no paths
            # of customer content), so an unavailable result can be traced without guessing.
            _log.warning(
                "validation unavailable for %s: %s: %s", request.request_id, type(exc).__name__, str(exc)[:200]
            )
            error = _finding("validation_unavailable", "validator-unavailable", request.stack_dir)
            outcome = self._outcome(request, UNAVAILABLE, "checks", [error], attempt)
        if self._store.record(request.request_id, outcome) is False:
            outcome = replace(outcome, recorded=False)
        return outcome

    def _outcome(
        self,
        request: ValidationInput,
        status: str,
        stage: str,
        findings: list[dict[str, Any]],
        attempt: int,
        mode: str = "real",
    ) -> ValidationOutcome:
        return build_outcome(
            request, status, stage, findings, attempt=attempt, max_attempts=self._max_attempts, mode=mode
        )

    # --- pre-init (F01) -----------------------------------------------------

    @staticmethod
    @contextmanager
    def pre_init(request: ValidationInput) -> Iterator[tuple[list[dict[str, Any]], dict[str, dict[str, bytes]]]]:
        """Yields (findings, sides). sides holds the *.tf bytes of the stack for base and candidate."""
        stack = request.stack_dir

        def refuse(code: str, path: str = stack) -> tuple[list[dict[str, Any]], dict[str, dict[str, bytes]]]:
            return [_finding(code.replace("-", "_"), code, path)], {}

        patch_bytes = request.patch.encode("utf-8")
        if hashlib.sha256(patch_bytes).hexdigest() != request.diff_sha256:
            yield refuse("diff-digest-mismatch")
            return
        if not request.patch.strip():
            yield refuse("empty-diff")
            return
        if len(patch_bytes) > MAX_PATCH_BYTES:
            yield refuse("diff-too-large")
            return
        if not _SHA.fullmatch(request.base_sha) or not _BRANCH.fullmatch(request.base_branch):
            yield refuse("base-not-authorized")
            return
        tip = git(["rev-parse", "--verify", f"refs/heads/{request.base_branch}^{{commit}}"], cwd=request.source_repo)
        if tip.decode().strip() != request.base_sha:
            yield refuse("base-moved")
            return

        manager = candidate_tree(request.source_repo, request.base_sha, request.patch)
        try:
            candidate = manager.__enter__()
        except GitError:
            yield refuse("patch-does-not-apply")
            return
        try:
            yield _check_candidate(candidate, request)
        finally:
            manager.__exit__(None, None, None)

    # --- validator job (F03) ------------------------------------------------

    def _run(
        self, request: ValidationInput, sides: dict[str, dict[str, bytes]]
    ) -> tuple[str, list[dict[str, Any]], str]:
        job_id = f"{request.request_id}-{uuid.uuid4().hex[:12]}"
        job = self._jobs / job_id
        try:
            self._write_job(job, sides)
            result = self._wait_result(job)
            status, findings = _judge(request.stack_dir, job, job_id, result, sides)
            # Only the real worker declares "real". A result without the declaration is recorded as simulated.
            mode = "real" if result is None or result.get("mode") == "real" else "simulated"
            return status, findings, mode
        finally:
            shutil.rmtree(job, ignore_errors=True)

    def _write_job(self, job: Path, sides: dict[str, dict[str, bytes]]) -> None:
        self._jobs.mkdir(parents=True, exist_ok=True)
        staging = job.with_name(f".{job.name}")
        (staging / "out").mkdir(parents=True)
        for side, files in sides.items():
            (staging / side).mkdir()
            for name, data in files.items():
                (staging / side / name).write_bytes(data)
        # The validator runs as another non-root user and writes its result here.
        os.chmod(staging, 0o777)  # noqa: S103
        os.chmod(staging / "out", 0o777)  # noqa: S103
        staging.rename(job)  # the worker sees a complete job or none

    def _wait_result(self, job: Path) -> dict[str, Any] | None:
        deadline = time.monotonic() + self._wait
        result = job / "result.json"
        while not result.is_file():
            if time.monotonic() >= deadline:
                return None
            time.sleep(self._poll)
        try:
            data = json.loads(_read(result))
        except ValueError:
            return None
        return data if isinstance(data, dict) else None


def _shown(path: str) -> str:
    return "stack" if path in ("", ".") else path


def _agent_static_findings(request: ValidationInput, findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Drop findings whose path and rule already appear on the base. Extra counts stay with the agent."""
    inherited = _base_static_counts(request, {item["path"] for item in findings})
    kept: list[dict[str, Any]] = []
    for item in findings:
        key = (item["path"], item["rule_id"])
        if inherited[key]:
            inherited[key] -= 1
            continue
        kept.append(item)
    return kept


def _base_static_counts(request: ValidationInput, paths: Collection[str]) -> Counter[tuple[str, str]]:
    """Static findings already present on the recorded base, keyed by shown path and rule."""
    stack = request.stack_dir
    prefix = "root/" if stack == "." else ""
    files: list[ChangedFile] = []
    for path in sorted(paths):
        if path in ("stack", stack, ".", ""):
            continue
        try:
            data = git(["cat-file", "blob", f"{request.base_sha}:{path}"], cwd=request.source_repo)
        except GitError:
            continue
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            continue
        files.append(ChangedFile(prefix + path, text))
    if not files:
        return Counter()
    try:
        static = check_stack_files("root" if stack == "." else stack, files)
    except ValueError:
        return Counter()
    return Counter((_shown(item.path.removeprefix(prefix)), item.rule) for item in static)


def _finding(code: str, rule: str, path: str, line: int = 0) -> dict[str, Any]:
    finding: dict[str, Any] = {
        "finding_code": code,
        "rule_id": rule,
        "path": _shown(path),
        "message_code": code,
        "severity": "error",
    }
    if line > 0:
        finding["line"] = line
    return finding


def _check_candidate(
    candidate: Candidate, request: ValidationInput
) -> tuple[list[dict[str, Any]], dict[str, dict[str, bytes]]]:
    stack = request.stack_dir
    findings: list[dict[str, Any]] = []

    def add(rule: str, path: str, line: int = 0) -> None:
        findings.append(_finding(rule.replace("-", "_"), rule, path, line))

    if not candidate.changes:
        add("empty-diff", stack)
    if len(candidate.changes) > MAX_CHANGED:
        add("too-many-files", stack)
        return findings, {}

    changed: list[ChangedFile] = []
    for status, mode, path in candidate.changes:
        text = ""
        if status != "D":
            if mode == "120000":
                add("symlink", path)
                continue
            if mode != "100644":
                add("file-mode", path)  # executable script or submodule
                continue
            data = git(["cat-file", "blob", f"{candidate.tree}:{path}"], cwd=candidate.repo)
            try:
                text = data.decode("utf-8")
            except UnicodeDecodeError:
                add("binary-content", path)
                continue
            if "\0" in text:
                add("binary-content", path)
                continue
        # Only top-level files of the stack are validated, so nothing below or beside it may change.
        if (posixpath.dirname(path) or ".") != stack:
            add("path-outside-stack", path)
            continue
        changed.append(ChangedFile(path, text))

    # The static rules need a named folder; a repository-root stack is checked under a neutral prefix.
    prefix = "root/" if stack == "." else ""
    try:
        static = check_stack_files(
            "root" if stack == "." else stack, [ChangedFile(prefix + f.path, f.text) for f in changed]
        )
    except ValueError:
        add("stack-dir-invalid", stack)
        return findings, {}
    for item in static:
        add(item.rule, item.path.removeprefix(prefix), item.line)
    if findings:
        return findings, {}

    base_files = _tree_files(candidate, request.base_sha)
    new_files = _tree_files(candidate, candidate.tree)
    detected = _detect(candidate, candidate.tree, stack)
    if detected.refusal is not None or detected.stack != stack:
        code = detected.refusal.code.value if detected.refusal is not None else "stack_mismatch"
        findings.append(_finding(code, code.replace("_", "-"), stack))
        return findings, {}

    sides: dict[str, dict[str, bytes]] = {}
    declared: dict[str, set[ProviderDeclaration]] = {}
    for side, files in (("base", base_files), ("candidate", new_files)):
        content = {}
        declared[side] = set()
        for path, (mode, blob) in files.items():
            if (posixpath.dirname(path) or ".") != stack or not path.endswith(".tf"):
                continue
            if mode != "100644":
                add("symlink" if mode == "120000" else "file-mode", path)
                continue
            data = git(["cat-file", "blob", blob], cwd=candidate.repo)
            content[posixpath.basename(path)] = data
            try:
                body = hcl2.loads(data.decode("utf-8"))
            except Exception:  # the parser message can echo source text, so it is not kept
                add("hcl-syntax", path)
                continue
            if side == "candidate" and body.get("module"):
                add("module-not-approved", path)  # no module is approved in the validator
            declared[side].update(_providers(body))
        if content:
            sides[side] = content
    trust = check_providers(declared["candidate"] - declared["base"], (), PINNED_PROVIDER)
    for refusal in trust.refusals:
        add(refusal.reason.value, stack)
    return (findings, {}) if findings else ([], sides)


def _detect(candidate: Candidate, treeish: str, stack: str) -> StackDetection:
    files = _tree_files(candidate, treeish)
    texts = {
        path: git(["cat-file", "blob", blob], cwd=candidate.repo).decode("utf-8", "replace")
        for path, (mode, blob) in files.items()
        if path.endswith(".tf") and mode == "100644"
    }
    return detect_stack(files, texts, None if stack == "." else stack)


def _tree_files(candidate: Candidate, treeish: str) -> dict[str, tuple[str, str]]:
    raw = git(["ls-tree", "-r", "-z", "--full-tree", treeish], cwd=candidate.repo).decode("utf-8", "replace")
    files = {}
    for entry in filter(None, raw.split("\0")):
        meta, path = entry.split("\t", 1)
        mode, _kind, blob = meta.split(" ")
        files[path] = (mode, blob)
    return files


def _providers(body: dict[str, Any]) -> Iterator[ProviderDeclaration]:
    def plain(value: Any) -> str | None:
        return value.strip('"') if isinstance(value, str) else None

    for terraform in body.get("terraform") or []:
        for block in terraform.get("required_providers") or []:
            for name, spec in block.items():
                if name.startswith("__"):
                    continue
                spec = spec if isinstance(spec, dict) else {}
                source = plain(spec.get("source", spec.get('"source"')))
                if source is not None and source.count("/") == 1:
                    source = f"registry.terraform.io/{source}"
                yield ProviderDeclaration(plain(name) or "", source, plain(spec.get("version", spec.get('"version"'))))


def _read(path: Path) -> str:
    """A validator output file, bounded. A link or an oversized file is refused."""
    if path.is_symlink() or path.stat().st_size > MAX_OUTPUT_BYTES:
        raise ValueError("validator output refused")
    return path.read_text(encoding="utf-8", errors="replace")


def source_digest(files: dict[str, bytes]) -> str:
    """The same value as `sha256sum *.tf | sha256sum` in the worker."""
    listing = "".join(f"{hashlib.sha256(files[name]).hexdigest()}  {name}\n" for name in sorted(files))
    return hashlib.sha256(listing.encode("utf-8")).hexdigest()


class _ToolError(Exception):
    pass


def _judge(
    stack: str, job: Path, job_id: str, result: dict[str, Any] | None, sides: dict[str, dict[str, bytes]]
) -> tuple[str, list[dict[str, Any]]]:
    unavailable = (UNAVAILABLE, [_finding("validation_unavailable", "validator-unavailable", stack)])
    try:
        if result is None or result.get("job_id") != job_id:
            return unavailable
        for side, files in sides.items():
            if result[side]["digest"] != source_digest(files):
                return unavailable
        code = int(result["candidate"]["exit"])
        if code == 0:
            if not _phases_complete(job, "candidate", zeros=True):
                return unavailable
            if not _base_phases_ok(job, result, sides):
                return unavailable
            return PASSED, []
        if code == 5:
            return FAILED, [_finding("source_rejected", "validator-source-rejected", stack)]
        if code == DEPENDENCY_NOT_PREPARED_EXIT:
            # A required provider or module is not in the prepared set. Infrastructure, not a customer error: the
            # correction attempt is not charged (the run is not recorded as FAILED).
            return UNAVAILABLE, [_finding("provider_not_prepared", "provider-not-prepared", stack)]
        if code != 1:
            return unavailable
        phases = _phases(job, "candidate")
        bad = {name for name, rc in phases.items() if rc != 0}
        if not bad or any(rc >= 124 for rc in phases.values()):
            return unavailable
        findings = [
            _finding(f"terraform_{name}", f"terraform-{name}", stack)
            for name in ("fmt", "init", "validate")
            if name in bad
        ]
        scans = bad & {"tflint", "trivy"}
        if scans:
            findings.extend(_new_scan_findings(stack, job, result, sides, scans))
    except (KeyError, TypeError, ValueError, OSError, _ToolError):
        return unavailable
    return (FAILED, findings) if findings else (PASSED, [])


def _phases(job: Path, side: str) -> dict[str, int]:
    phases: dict[str, int] = {}
    for name, rc in _PHASE.findall(_read(job / "out" / f"{side}.log")):
        phases.setdefault(name, int(rc))
    return phases


def _phases_complete(job: Path, side: str, *, zeros: bool) -> bool:
    """A verdict counts only when fmt, tflint, trivy, init and validate are all in the log."""
    phases = _phases(job, side)
    if any(name not in phases for name in _REQUIRED_PHASES):
        return False
    if any(rc >= 124 for rc in phases.values()):
        return False
    return not zeros or all(phases[name] == 0 for name in _REQUIRED_PHASES)


def _base_phases_ok(job: Path, result: dict[str, Any], sides: dict[str, dict[str, bytes]]) -> bool:
    """When the base side was judged, it also needs every phase. Exit 0 requires every phase to be 0."""
    if "base" not in sides:
        return True
    base_code = int(result["base"]["exit"])
    if base_code not in (0, 1):
        return False
    return _phases_complete(job, "base", zeros=(base_code == 0))


def _new_scan_findings(
    stack: str, job: Path, result: dict[str, Any], sides: dict[str, dict[str, bytes]], failed: set[str]
) -> list[dict[str, Any]]:
    """Lint and scan findings that are new against the base, or sit in a changed block."""
    snapshots = {}
    for side in ("base", "candidate"):
        files = sides.get(side, {})
        parsed: list[ScannerFinding] = []
        if files:
            if int(result[side]["exit"]) not in (0, 1):
                raise _ToolError
            parsed = _tflint(stack, job / "out" / f"{side}.tflint.json", files)
            parsed += _trivy(stack, job / "out" / f"{side}.trivy.json")
        texts = [ChangedFile(_join(stack, name), data.decode("utf-8")) for name, data in files.items()]
        snapshots[side] = build_snapshot(texts, parsed)
    checks = {"tflint": CHECK_TFLINT, "trivy": CHECK_TRIVY}
    for name in failed:
        if not any(f.check == checks[name] for f in snapshots["candidate"].findings):
            raise _ToolError  # the tool failed without a finding
    return [
        _finding(
            f"{'tflint' if item.check == CHECK_TFLINT else 'trivy'}_finding",
            item.code,
            item.file,
            item.line,
        )
        for item in blocking_findings(snapshots["base"], snapshots["candidate"])
    ]


def _join(stack: str, name: str) -> str:
    return name if stack == "." else f"{stack}/{name}"


def _tflint(stack: str, path: Path, files: dict[str, bytes]) -> list[ScannerFinding]:
    report = json.loads(_read(path))
    if report.get("errors"):
        raise _ToolError
    findings = []
    for issue in report["issues"]:
        name = posixpath.basename(issue["range"]["filename"])
        line = int(issue["range"]["start"]["line"])
        address = _enclosing_block(files.get(name, b"").decode("utf-8", "replace"), line)
        findings.append(ScannerFinding(CHECK_TFLINT, issue["rule"]["name"], _join(stack, name), address, line))
    return findings


def _enclosing_block(text: str, line: int) -> str:
    """Address of the top-level resource or data block that holds `line`, or "" (canonical fmt layout)."""
    address = ""
    for number, content in enumerate(text.split("\n")[:line], start=1):
        block = _BLOCK.match(content)
        if block:
            address = f"{'data.' if block[1] == 'data' else ''}{block[2]}.{block[3]}"
        elif content.startswith("}") and number < line:
            address = ""
    return address


def _trivy(stack: str, path: Path) -> list[ScannerFinding]:
    report = json.loads(_read(path))
    findings = []
    for target in report.get("Results") or []:
        for item in target.get("Misconfigurations") or []:
            if item.get("Status", "FAIL") != "FAIL":
                continue
            cause = item.get("CauseMetadata") or {}
            resource = str(cause.get("Resource") or "")
            findings.append(
                ScannerFinding(
                    CHECK_TRIVY,
                    item["ID"],
                    _join(stack, posixpath.basename(target["Target"])),
                    resource if re.fullmatch(r"(?:data\.)?[a-z][a-z0-9_]*\.[A-Za-z0-9_-]+", resource) else "",
                    int(cause.get("StartLine") or 0),
                )
            )
    return findings
