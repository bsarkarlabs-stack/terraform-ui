"""Disposable fixture repository for the validation and promotion tests. The HCL is copied from the existing
benign fixtures in tests/fixtures/hcl; a request change is a comment-only file, so no Terraform is authored here."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from app.services.validation import ValidationInput, ValidationOutcome, git, source_digest

FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "hcl"
STACK = "stacks/net"
IDENTITY = ["-c", "user.name=fixture", "-c", "user.email=fixture@sbe.invalid"]


class MemoryStore:
    def __init__(self) -> None:
        self.runs: list[ValidationOutcome] = []
        self.commits: dict[tuple[str, str], str] = {}

    def failed_attempts(self, request_id: str) -> int:
        return sum(run.status == "failed" for run in self.runs)

    def record(self, request_id: str, outcome: ValidationOutcome) -> None:
        self.runs.append(outcome)

    def may_commit(self, request_id: str, diff_sha256: str, base_sha: str) -> bool:
        return True

    def record_commit(self, request_id: str, diff_sha256: str, base_sha: str, branch: str, commit_sha: str) -> None:
        assert self.commits.setdefault((request_id, diff_sha256), commit_sha) == commit_sha


def make_source(root: Path, fixture: str = "valid-subnet", extra: dict[str, bytes] | None = None) -> Path:
    repo = root / "source"
    (repo / STACK).mkdir(parents=True)
    for item in (FIXTURES / fixture).iterdir():
        shutil.copyfile(item, repo / STACK / item.name)
    for name, data in (extra or {}).items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_bytes(data)
    git(["init", "--quiet", "--initial-branch=main"], cwd=repo)
    commit(repo, "base")
    return repo


def commit(repo: Path, message: str) -> str:
    git(["add", "-A"], cwd=repo)
    git([*IDENTITY, "commit", "--quiet", "--allow-empty", "-m", message], cwd=repo)
    return head(repo)


def head(repo: Path) -> str:
    return git(["rev-parse", "refs/heads/main"], cwd=repo).decode().strip()


def note(text: str = "requested change") -> Callable[[Path], None]:
    return lambda clone: (clone / STACK / "request.tf").write_bytes(f"# {text}\n".encode())


def write(name: str, data: bytes) -> Callable[[Path], None]:
    def change(clone: Path) -> None:
        (clone / name).parent.mkdir(parents=True, exist_ok=True)
        (clone / name).write_bytes(data)

    return change


def symlink(name: str) -> Callable[[Path], None]:
    return lambda clone: os.symlink("/etc/hostname", clone / name)


def request_for(source: Path, change: Callable[[Path], None], request_id: str = "req-0a1b2c3d") -> ValidationInput:
    clone = source.parent / f"clone-{len(list(source.parent.iterdir()))}"
    git(["clone", "--quiet", "--no-local", "--", str(source), str(clone)], cwd=source.parent)
    change(clone)
    git(["add", "-A"], cwd=clone)
    patch = git(["diff", "--cached", "--no-color", "--binary"], cwd=clone).decode("utf-8")
    digest = hashlib.sha256(patch.encode("utf-8")).hexdigest()
    return ValidationInput(request_id, source, "main", head(source), patch, digest, STACK)


@contextmanager
def simulated_worker(
    work: Path, sides: dict[str, tuple[int, str, dict[str, object]]], *, tamper: bool = False
) -> Iterator[list[str]]:
    """sides: side name -> (exit code, check log, {"tflint": report, "trivy": report})."""
    jobs, seen, stop = work / "_validation", [], threading.Event()

    def run() -> None:
        while not stop.wait(0.02):
            for job in jobs.glob("req-*") if jobs.is_dir() else []:
                if job.name in seen:
                    continue
                seen.append(job.name)
                result: dict[str, object] = {"job_id": job.name}
                for side, (code, log, reports) in sides.items():
                    files = {p.name: p.read_bytes() for p in (job / side).iterdir()}
                    (job / "out" / f"{side}.log").write_text(log)
                    for tool, report in reports.items():
                        (job / "out" / f"{side}.{tool}.json").write_text(json.dumps(report))
                    result[side] = {"exit": code, "digest": "0" * 64 if tamper else source_digest(files)}
                (job / "result.tmp").write_text(json.dumps(result))
                (job / "result.tmp").rename(job / "result.json")

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    try:
        yield seen
    finally:
        stop.set()
        thread.join()


def log(**exits: int) -> str:
    return "".join(f"== {name}: exit {code}\n" for name, code in exits.items())


PASS = (0, log(fmt=0, tflint=0, trivy=0, init=0, validate=0), {})


def log(**exits: int) -> str:
    return "".join(f"== {name}: exit {code}\n" for name, code in exits.items())


PASS: tuple[int, str, dict[str, object]] = (0, log(fmt=0, tflint=0, trivy=0, init=0, validate=0), {})
