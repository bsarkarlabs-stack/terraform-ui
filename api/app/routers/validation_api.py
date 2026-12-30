"""Stage F validation report (F06). Read only: validation results and the local commit of one request.

Access is the same as the request detail: the project from the path, then the target check. A hidden request is 404.
The rows are written by app/services/lifecycle_store.py. Stored findings are passed through the sanitiser again
before they leave the API, so only the fixed finding shape is ever returned.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any, Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy import func, select

from app.auth.identity import runtime_engine
from app.auth.rbac import ProjectContext, require_project, visible_target_ids
from app.db.schema import code_revisions, local_commits, requests, validation_results
from app.domain.validation_feedback import sanitize_findings
from app.services.requests_db import get_request
from app.services.workspace_feedback import feedback_response

router = APIRouter(prefix="/api/v1/projects/{slug}/requests", tags=["validation"])

MAX_RUNS = 20
MAX_SHOWN_FINDINGS = 50
TOOL_PHASES = ("fmt", "tflint", "trivy", "init", "validate")


class PhaseOut(BaseModel):
    id: str
    state: str  # passed | failed | skipped | unknown


class FindingOut(BaseModel):
    finding_code: str
    rule_id: str
    path: str
    line: int | None
    severity: str
    retryable: bool


class ValidationFeedbackFindingOut(BaseModel):
    """One sanitised finding in the F04 shape: ValidationFinding.model_dump(), with retryable overwritten."""

    finding_code: str
    rule_id: str
    path: str
    line: int | None
    message_code: str
    severity: str
    retryable: bool


class ValidationFeedbackOut(BaseModel):
    """Same keys and status values as feedback_response. Pending queued/not_run are a different builder."""

    request_id: str
    status: Literal["passed", "failed", "unavailable"]
    attempt: int
    max_attempts: int
    retries_remaining: int
    terminal: bool
    next_action: str
    findings: list[ValidationFeedbackFindingOut]
    omitted_count: int
    base_sha: str
    diff_sha256: str
    mode: str


class RunOut(BaseModel):
    revision: int
    status: str  # passed | failed | unavailable
    mode: str  # real | simulated, as recorded
    base_sha: str
    diff_sha256: str
    phases: list[PhaseOut]
    findings: list[FindingOut]
    findings_total: int
    at: str


class CommitOut(BaseModel):
    revision: int
    branch: str
    base_sha: str
    commit_sha: str
    at: str


class ValidationReportOut(BaseModel):
    code: str
    latest_revision: int | None
    max_attempts: int
    failed_attempts: int
    runs: list[RunOut]  # newest first
    commit: CommitOut | None  # the local commit of the latest revision only
    feedback: ValidationFeedbackOut | None  # the newest run in the shape Cursor gets (F04)


def phases_of(status: str, rule_ids: Iterable[str]) -> list[dict[str, str]]:
    """Step states from what is stored: the status and the rule IDs. Nothing is reported as passed without a pass."""
    rules = set(rule_ids)
    names = ("pre_init", *TOOL_PHASES)
    if status == "passed":
        return [{"id": name, "state": "passed"} for name in names]
    if status != "failed":
        return [{"id": name, "state": "unknown"} for name in names]
    if "validation-retry-limit" in rules:
        return [{"id": name, "state": "skipped"} for name in names]
    failed = {name for name in ("fmt", "init", "validate") if f"terraform-{name}" in rules}
    # A scan finding keeps the rule ID of its tool: tflint names start with "terraform_" or "aws_", Trivy IDs with
    # "AVD-" or a provider prefix such as "AWS-".
    scans = {rule for rule in rules if not rule.startswith("terraform-")}
    if scans and all(rule.startswith(("AVD-", "AWS-", "terraform_", "aws_")) for rule in scans):
        failed |= {"trivy" if rule.startswith(("AVD-", "AWS-")) else "tflint" for rule in scans}
    elif scans:
        # Any other rule is a refusal before the tools ran.
        return [{"id": name, "state": "failed" if name == "pre_init" else "skipped"} for name in names]

    def state(name: str) -> str:
        if name in failed:
            return "failed"
        return "skipped" if name == "validate" and "init" in failed else "passed"

    return [{"id": name, "state": state(name)} for name in names]


@router.get("/{code}/validation", response_model=ValidationReportOut)
def validation(request: Request, code: str, ctx: ProjectContext = Depends(require_project("read"))) -> dict[str, Any]:
    results = validation_results
    with runtime_engine(request).connect() as conn:
        get_request(conn, ctx.project_id, code, visible_target_ids(conn, ctx, "read"))  # 404 when hidden
        request_id = conn.execute(
            select(requests.c.id).where(requests.c.code == code, requests.c.project_id == ctx.project_id)
        ).scalar_one()
        latest = conn.execute(
            select(func.max(code_revisions.c.sequence)).where(code_revisions.c.request_id == request_id)
        ).scalar_one()
        failed = conn.execute(
            select(func.count())
            .select_from(results)
            .where(results.c.request_id == request_id, results.c.status == "failed")
        ).scalar_one()
        rows = conn.execute(
            select(
                code_revisions.c.sequence,
                results.c.status,
                results.c.mode,
                results.c.base_sha,
                results.c.diff_sha256,
                results.c.errors,
                results.c.created_at,
            )
            .join(code_revisions, code_revisions.c.id == results.c.code_revision_id)
            .where(results.c.request_id == request_id, results.c.project_id == ctx.project_id)
            .order_by(results.c.created_at.desc(), code_revisions.c.sequence.desc())
            .limit(MAX_RUNS)
        ).all()
        commit = conn.execute(
            select(
                code_revisions.c.sequence,
                local_commits.c.branch,
                local_commits.c.base_sha,
                local_commits.c.commit_sha,
                local_commits.c.created_at,
            )
            .join(code_revisions, code_revisions.c.id == local_commits.c.code_revision_id)
            .where(
                local_commits.c.request_id == request_id,
                local_commits.c.project_id == ctx.project_id,
                code_revisions.c.sequence == latest,
            )
        ).first()

    runs = []
    for row in rows:
        findings = sanitize_findings(row.errors).findings
        runs.append(
            {
                "revision": row.sequence,
                "status": row.status,
                "mode": row.mode,
                "base_sha": row.base_sha,
                "diff_sha256": row.diff_sha256,
                "phases": phases_of(row.status, (f.rule_id for f in findings)),
                "findings": [f.model_dump(exclude={"message_code"}) for f in findings[:MAX_SHOWN_FINDINGS]],
                "findings_total": len(findings),
                "at": row.created_at.isoformat(),
            }
        )
    max_attempts = request.app.state.app_settings.max_attempts
    feedback = None
    if rows:
        newest = rows[0]
        feedback = feedback_response(
            code,
            status=newest.status,
            # The run number: failed runs up to and including a failed one, else those before plus one.
            attempt=failed if newest.status == "failed" else failed + 1,
            max_attempts=max_attempts,
            findings=newest.errors,
            diff_sha256=newest.diff_sha256,
            base_sha=newest.base_sha,
            mode=newest.mode,
        )
    return {
        "code": code,
        "feedback": feedback,
        "latest_revision": latest,
        "max_attempts": max_attempts,
        "failed_attempts": failed,
        "runs": runs,
        "commit": None
        if commit is None
        else {
            "revision": commit.sequence,
            "branch": commit.branch,
            "base_sha": commit.base_sha,
            "commit_sha": commit.commit_sha,
            "at": commit.created_at.isoformat(),
        },
    }
