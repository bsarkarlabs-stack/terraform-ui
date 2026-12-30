"""Stage F validation orchestration (F01, F03, F04 wiring; master 17.14, D-020).

Order: pre-init checks on the stored patch, then one job folder for the offline validator container, then its
typed result, then bounded feedback. A rejected input never reaches the validator: no job folder is written.

The candidate tree is built in a temporary bare clone with a private index. Nothing is checked out, so a symlink
or other special file in a patch is never created on disk. The API has no Docker socket. It only writes the job
folder on the work volume and reads the result that validator/worker.sh writes.

A tool error, a missing tool or a timeout is `unavailable`. It is never a pass.
"""

from __future__ import annotations

import hashlib
import json
import os
import posixpath
import re
import shutil
import subprocess
import tempfile
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Final, Protocol

import hcl2

from app.domain.iac_lint_scan import (
    CHECK_TFLINT,
    CHECK_TRIVY,
    ScannerFinding,
    blocking_findings,
    build_snapshot,
)
from app.domain.iac_static_checks import ChangedFile, check_stack_files
from app.domain.request_state import RequestState
from app.domain.stack_detection import detect_stack
from app.domain.trusted_sources import PinnedProvider, ProviderDeclaration, check_providers
from app.domain.validation_feedback import ValidationFeedback, sanitize_findings
from app.domain.validation_retry import RetryOutcome, decide_retry
from app.integrations.source_hosts import NO_EXEC_OPTIONS, git_env

PASSED: Final = "passed"
FAILED: Final = "failed"
UNAVAILABLE: Final = "unavailable"

PINNED_PROVIDER: Final = PinnedProvider(version="5.100.0")  # the only provider in the validator mirror
MAX_PATCH_BYTES: Final = 200 * 1024
MAX_CHANGED: Final = 50
MAX_OUTPUT_BYTES: Final = 1024 * 1024
MAX_ERRORS_BYTES: Final = 8000  # validation_results.errors is limited to 8192 bytes
# The only folder the validator container may mount. It never sees the request clones or the diffs.
JOBS_DIR: Final = "_validation"

_SHA = re.compile(r"[0-9a-f]{40}")
_BRANCH = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,100}")
_REQUEST_ID = re.compile(r"req-[a-z0-9][a-z0-9-]{0,58}")
_PHASE = re.compile(r"^== (fmt|tflint|trivy|init|validate): exit (\d+)\s*$", re.MULTILINE)
_REQUIRED_PHASES = ("fmt", "tflint", "trivy", "init", "validate")
_BLOCK = re.compile(r'^\s*(resource|data)\s+"([^"]+)"\s+"([^"]+)"')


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
        raise GitError(f"git {args[0]} failed")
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
            with self._pre_init(request) as (findings, sides):
                if findings:
                    outcome = self._outcome(request, FAILED, "pre_init", findings, attempt)
                else:
                    status, findings, mode = self._run(request, sides)
                    outcome = self._outcome(request, status, "checks", findings, attempt, mode)
        except (GitError, OSError):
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
        terminal = (
            status == FAILED
            and decide_retry(attempts=attempt, max_attempts=self._max_attempts).outcome is RetryOutcome.FAILED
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

    # --- pre-init (F01) -----------------------------------------------------

    @contextmanager
    def _pre_init(self, request: ValidationInput) -> Iterator[tuple[list[dict[str, Any]], dict[str, dict[str, bytes]]]]:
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


def _finding(code: str, rule: str, path: str, line: int = 0) -> dict[str, Any]:
    finding: dict[str, Any] = {
        "finding_code": code,
        "rule_id": rule,
        "path": "stack" if path in ("", ".") else path,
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
    texts = {
        path: git(["cat-file", "blob", blob], cwd=candidate.repo).decode("utf-8", "replace")
        for path, (mode, blob) in new_files.items()
        if path.endswith(".tf") and mode == "100644"
    }
    detected = detect_stack(new_files, texts, None if stack == "." else stack)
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
