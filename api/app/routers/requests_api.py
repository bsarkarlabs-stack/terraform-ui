"""Persistent request endpoints (B.3). Every route is project-scoped through require_project, and writes and reads
on a target go through the target-level check (B.2)."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.auth.identity import runtime_engine
from app.auth.rbac import PERMISSIONS, ProjectContext, require_project, target_allowed, visible_target_ids
from app.db.schema import code_revisions, requests
from app.domain.leases import LeaseError
from app.domain.request_state import WITHDRAWABLE, RequestState, TransitionError
from app.domain.secret_check import contains_secret
from app.services.inventory import ModifyReferenceError, refuse_hidden_target, visible_active_target_id
from app.services.request_queue import ScopeError
from app.services.requests_db import (
    check_account_ids,
    create_request,
    dashboard_actor,
    get_request,
    list_requests,
)
from app.services.workspace import DIFFS_FOLDER, WorkspaceError

router = APIRouter(prefix="/api/v1/projects/{slug}/requests", tags=["requests"])


class CreateRequestIn(BaseModel):
    target_key: str = Field(min_length=1, max_length=64)
    operation: Literal["create", "modify"]
    resource_type: str = Field(min_length=3, max_length=128)
    summary: str = Field(min_length=3, max_length=200)
    configuration: dict[str, Any] = Field(default_factory=dict)
    # D.7: a modify request may name an inventory item of this project and target. Optional, so the Stage C
    # typed-reference path (C4-5) still works when it is absent.
    existing_item_id: uuid.UUID | None = None


class RequestOut(BaseModel):
    code: str
    state: str
    origin: str
    operation: str
    resource_type: str
    summary: str
    target_key: str
    created_at: str


class HistoryOut(BaseModel):
    from_state: str | None
    to_state: str
    actor_type: str
    actor_id: str
    reason: str | None
    at: str


class RequestDetailOut(RequestOut):
    configuration: dict[str, Any]
    lease_holder: str | None  # agent name holding the active lease; never the lease token
    # The caller may withdraw this request now: a permitted role, the creator or a project admin, and an eligible state.
    can_withdraw: bool = False
    workspace: str | None  # the claimed workspace folder (the request code) while a claim holds it, else None
    base_branch: str | None  # the dashboard-selected branch the last claim used as its base
    base_sha: str | None  # the commit of that base, recorded at the first claim and reused by retries
    feature_branch: str | None  # the request's feature branch, created from the base
    workspace_mode: str | None  # isolated or worktree, as the last claim was made
    history: list[HistoryOut]


@router.get("", response_model=list[RequestOut])
def list_all(
    request: Request,
    state: str | None = Query(default=None, max_length=24),
    offset: int = Query(default=0, ge=0, le=100000),
    limit: int = Query(default=25, ge=1, le=100),
    ctx: ProjectContext = Depends(require_project("read")),
) -> list[dict[str, Any]]:
    """One page of requests, newest first (C4-3). Hidden targets are filtered out (B.2)."""
    with runtime_engine(request).connect() as conn:
        visible = visible_target_ids(conn, ctx, "read")
        return list_requests(conn, ctx.project_id, visible, state=state, offset=offset, limit=limit)


DIFF_LIMIT_BYTES = 200 * 1024
REDACTED_LINE = "[redacted: this line looks like a secret]"


class DiffOut(BaseModel):
    code: str
    revision: int | None
    changed_files: list[str]
    diff: str
    truncated: bool
    redacted_lines: int
    made_by: str


@router.get("/{code}/diff", response_model=DiffOut)
def diff(request: Request, code: str, ctx: ProjectContext = Depends(require_project("read"))) -> DiffOut:
    """The latest code revision of a request (C5-1, C5-4, A7).

    Access: the request must be in this project and on a target the caller may read (404 otherwise). The file is
    read only from the diffs folder, by file name, and the size is capped. Lines that look like secrets are removed
    before the text leaves the API. The diff was written by the Cursor Agent, never by the platform."""
    engine = runtime_engine(request)
    with engine.connect() as conn:
        get_request(conn, ctx.project_id, code, visible_target_ids(conn, ctx, "read"))  # 404 when hidden
        revision = conn.execute(
            select(code_revisions.c.sequence, code_revisions.c.changed_files, code_revisions.c.diff_path)
            .join(requests, requests.c.id == code_revisions.c.request_id)
            .where(requests.c.code == code, requests.c.project_id == ctx.project_id)
            .order_by(code_revisions.c.sequence.desc())
            .limit(1)
        ).first()
    if revision is None:
        return DiffOut(
            code=code,
            revision=None,
            changed_files=[],
            diff="",
            truncated=False,
            redacted_lines=0,
            made_by="Cursor Agent",
        )
    # diff_path is stored as the workspace writes it: relative to the work folder, starting with _diffs/ (save_diff).
    work_root = Path(request.app.state.work_root).resolve()
    root = (work_root / DIFFS_FOLDER).resolve()
    path = (work_root / str(revision.diff_path)).resolve()
    if path.parent != root or not path.is_file():
        raise HTTPException(status_code=404, detail="not found")
    with path.open("rb") as handle:
        raw = handle.read(DIFF_LIMIT_BYTES + 1)
    truncated = len(raw) > DIFF_LIMIT_BYTES
    text = raw[:DIFF_LIMIT_BYTES].decode("utf-8", errors="replace")
    kept: list[str] = []
    redacted = 0
    for line in text.splitlines():
        if contains_secret(line):
            kept.append(REDACTED_LINE)
            redacted += 1
        else:
            kept.append(line)
    return DiffOut(
        code=code,
        revision=int(revision.sequence),
        changed_files=[str(name) for name in revision.changed_files],
        diff="\n".join(kept),
        truncated=truncated,
        redacted_lines=redacted,
        made_by="Cursor Agent",
    )


@router.post("", response_model=RequestOut, status_code=201)
def create(
    body: CreateRequestIn,
    request: Request,
    response: Response,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=8, max_length=128)],
    ctx: ProjectContext = Depends(require_project("create_request")),
) -> dict[str, Any]:
    # M3: input is refused first, before any target lookup, so an account ID is a 400 whatever the target.
    check_account_ids(body.target_key, body.resource_type, body.summary, body.configuration)
    # A refused inventory reference is raised outside the transaction block, so the request is rolled back with it.
    outcome = "created"
    try:
        with runtime_engine(request).begin() as conn:
            # Visibility first (B.2): an unknown, inactive or hidden target is 404, whatever the role. Only a visible
            # target can answer 403, and only when the role lacks create_request on it.
            target_uuid = visible_active_target_id(conn, ctx, body.target_key)
            if target_uuid is None:
                refuse_hidden_target(conn, ctx, body.target_key, "create_request")
                outcome = "not_found"
            elif not target_allowed(conn, ctx, target_uuid, "create_request", body.target_key):
                outcome = "denied"
            else:
                _, code, created = create_request(
                    conn,
                    project_id=ctx.project_id,
                    actor=dashboard_actor(ctx.identity),
                    idempotency_key=idempotency_key,
                    target_key=body.target_key,
                    operation=body.operation,
                    resource_type=body.resource_type,
                    summary=body.summary,
                    configuration=body.configuration,
                    existing_item_id=body.existing_item_id,
                )
                detail = get_request(conn, ctx.project_id, code, visible_target_ids(conn, ctx, "read"))
    except ModifyReferenceError as refused:
        # Foreign-project and unknown items share the not_found code and message, so they cannot be told apart.
        # An item without an observed run is a conflict (409), never a server error.
        status = {"not_found": 404, "no_observed_run": 409, "stale_source": 409}.get(refused.code, 400)
        raise HTTPException(status_code=status, detail=str(refused)) from refused
    # The audit row of a refusal is committed above; only the answer is decided here.
    if outcome == "not_found":
        raise HTTPException(status_code=404, detail="not found")
    if outcome == "denied":
        raise HTTPException(status_code=403, detail="not allowed on this target")
    if not created:
        response.status_code = 200  # idempotent replay: the same request, not a new one
    detail.pop("history", None)
    return detail


class WithdrawIn(BaseModel):
    reason: str = Field(default="", max_length=500)


class WithdrawOut(BaseModel):
    code: str
    state: str


@router.post("/{code}/withdraw", response_model=WithdrawOut)
def withdraw(
    request: Request,
    code: str,
    body: WithdrawIn,
    ctx: ProjectContext = Depends(require_project("create_request")),
) -> WithdrawOut:
    """D-043: the creator of a request, or a project admin, withdraws it while it is still eligible.

    The queue closes any open claim in the same write, so the agent's later heartbeat or submit is refused as stale.
    A request that is not eligible (for example Validated, or already Rejected) is refused with its state named."""
    with runtime_engine(request).connect() as conn:
        creator = conn.execute(
            select(requests.c.created_by_user_id).where(
                requests.c.code == code, requests.c.project_id == ctx.project_id
            )
        ).first()
    if creator is None:
        raise HTTPException(status_code=404, detail="Request not found.")
    if ctx.role != "admin" and creator.created_by_user_id != ctx.identity.user_id:
        raise HTTPException(status_code=403, detail="Only the request creator or a project admin can withdraw it.")
    queue = request.app.state.queue
    try:
        saved = queue.withdraw(code, ctx.slug)  # the queue's records carry the project slug
    except ScopeError as exc:
        raise HTTPException(status_code=404, detail="Request not found.") from exc
    except (TransitionError, LeaseError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return WithdrawOut(code=code, state=saved.state.value)


@router.get("/{code}", response_model=RequestDetailOut)
def detail(request: Request, code: str, ctx: ProjectContext = Depends(require_project("read"))) -> dict[str, Any]:
    with runtime_engine(request).connect() as conn:
        found = get_request(conn, ctx.project_id, code, visible_target_ids(conn, ctx, "read"))
        creator = conn.execute(
            select(requests.c.created_by_user_id).where(
                requests.c.code == code, requests.c.project_id == ctx.project_id
            )
        ).first()
    found.update(_claim_base(request, code))
    found["can_withdraw"] = _may_withdraw(ctx, str(found["state"]), creator.created_by_user_id if creator else None)
    return found


def _may_withdraw(ctx: ProjectContext, state: str, creator_user_id: object) -> bool:
    """The same rule the withdraw route enforces, so the page offers only what the API will accept (D-043)."""
    try:
        eligible = RequestState(state) in WITHDRAWABLE
    except ValueError:
        return False
    if not eligible or ctx.role not in PERMISSIONS["create_request"]:
        return False
    return ctx.role == "admin" or (creator_user_id is not None and creator_user_id == ctx.identity.user_id)


def _claim_base(request: Request, code: str) -> dict[str, str | None]:
    """The base and branch of the request's last claim, from its stored binding. Names and SHAs only, never a path."""
    keys = ("base_branch", "base_sha", "feature_branch", "workspace_mode")
    empty: dict[str, str | None] = dict.fromkeys(keys)
    try:
        data = request.app.state.workspaces.binding(code)
    except WorkspaceError:
        return empty
    if not data:
        return empty
    return {key: (None if data.get(key) is None else str(data[key])) for key in keys}
