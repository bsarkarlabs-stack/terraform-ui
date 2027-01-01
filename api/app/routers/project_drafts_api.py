"""Create Project wizard: saved drafts, validation and creation (feature project_wizard, off answers 404).

A draft belongs to its creator. Other users get 404 for it, whatever their role. Saving never creates a project.
Creating a project needs the platform admin right (the same rule as POST /api/v1/projects), and every validated step
must pass first. The project row is written by the existing create route, so its rules and audit apply unchanged.
"""

from __future__ import annotations

import json
import os
import uuid
from datetime import datetime
from typing import Any
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Connection, select, update
from sqlalchemy.exc import IntegrityError

from app.auth.identity import Identity, current_identity, runtime_engine
from app.db.schema import project_drafts, projects, repository_connections
from app.discovery.config import ConnectionDetailError, check_default_branch, check_repo_ref
from app.discovery.source_registry import RegistryError, load_registry
from app.feature_flags import require_feature
from app.routers.project_admin_api import _refuse_account_ids, check_project_create, insert_project
from app.services.audit import record
from app.services.project_wizard import (
    FIXED_VALUES,
    PROVIDER_HOSTS,
    SLUG_RE,
    SLUG_TAKEN_MESSAGE,
    STEP_TITLES,
    VALIDATED_STEPS,
    Issue,
    blocking_issues,
    mandatory_tags,
    refused_text_path,
    suggest_targets,
    validate_draft,
)
from app.services.source_overview import OverviewError, overview
from app.services.workspace import WorkspaceError

router = APIRouter(
    prefix="/api/v1/project-drafts",
    tags=["projects"],
    dependencies=[Depends(require_feature("project_wizard"))],
)

MAX_PAYLOAD_BYTES = 64 * 1024
# Fixed 409 texts. The web action matches them to its own wording; the text is never shown as it is.
DRAFT_CREATED_DETAIL = "This draft already created its project."
PROJECT_SLUG_TAKEN_DETAIL = "A project with this slug already exists."
PROJECT_NOT_CREATED_DETAIL = "The project could not be created. Nothing was saved; try again."
# PostgreSQL's default name for the unnamed UNIQUE(slug) on projects (migration 0002_stage_b_schema).
PROJECTS_SLUG_CONSTRAINT = "projects_slug_key"


def _is_slug_conflict(exc: IntegrityError) -> bool:
    """True only when the database named the projects slug constraint as the violated one."""
    diag = getattr(exc.orig, "diag", None)
    return getattr(diag, "constraint_name", None) == PROJECTS_SLUG_CONSTRAINT


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DraftCreateIn(_Strict):
    name: str = Field(default="", max_length=120)
    step: int = Field(default=1, ge=1, le=9)
    payload: dict[str, Any] = Field(default_factory=dict)


class DraftSaveIn(_Strict):
    name: str | None = Field(default=None, max_length=120)
    step: int | None = Field(default=None, ge=1, le=9)
    payload: dict[str, Any]


class DraftSummaryOut(BaseModel):
    id: str
    name: str
    step: int
    status: str
    project_slug: str | None
    updated_at: datetime


class DraftOut(DraftSummaryOut):
    payload: dict[str, Any]
    created_at: datetime


class StepStatusOut(BaseModel):
    title: str
    status: str
    issues: list[dict[str, str]]


class ValidationOut(BaseModel):
    ready: bool
    steps: dict[int, StepStatusOut]


def _check_size(payload: dict[str, Any]) -> None:
    if len(json.dumps(payload, ensure_ascii=False).encode("utf-8")) > MAX_PAYLOAD_BYTES:
        raise HTTPException(status_code=413, detail="The draft is too large to save.")
    _refuse_account_ids(_Carrier(payload))
    # Every saved text, including steps that are only stored, is checked for secret shapes. The value is not echoed.
    path = refused_text_path(payload)
    if path is not None:
        raise HTTPException(
            status_code=400,
            detail={"field": f"payload.{path}", "reason": "This value looks like a secret and is not stored."},
        )


def _slug_in_use(conn: Any, payload: dict[str, Any]) -> bool:
    project = payload.get("project")
    slug = str(project.get("slug", "")).strip() if isinstance(project, dict) else ""
    if SLUG_RE.fullmatch(slug) is None:
        return False
    return conn.execute(select(projects.c.id).where(projects.c.slug == slug)).first() is not None


class _Carrier:
    """Lets the shared account-ID check walk any payload: it reads model_dump() like a request body."""

    def __init__(self, payload: dict[str, Any]) -> None:
        self._payload = payload

    def model_dump(self) -> dict[str, Any]:
        return {"payload": self._payload}


def _summary(row: Any) -> DraftSummaryOut:
    return DraftSummaryOut(
        id=str(row.id),
        name=row.name,
        step=row.step,
        status=row.status,
        project_slug=row.project_slug,
        updated_at=row.updated_at,
    )


def _full(row: Any) -> DraftOut:
    return DraftOut(
        id=str(row.id),
        name=row.name,
        step=row.step,
        status=row.status,
        project_slug=row.project_slug,
        updated_at=row.updated_at,
        created_at=row.created_at,
        payload=row.payload or {},
    )


def _owned(conn: Any, draft_id: uuid.UUID, identity: Identity) -> Any:
    row = conn.execute(
        select(project_drafts).where(
            project_drafts.c.id == draft_id,
            project_drafts.c.owner_user_id == identity.user_id,
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Not found")
    return row


@router.get("/meta", response_model=dict[str, Any])
def wizard_meta(identity: Identity = Depends(current_identity)) -> dict[str, Any]:
    """The rules the form must follow: mandatory tag names (configurable per install), fixed values, providers."""
    return {
        "steps": [
            {"step": number, "title": title, "validated": number in VALIDATED_STEPS}
            for number, title in STEP_TITLES.items()
        ],
        "mandatory_tags": list(mandatory_tags()),
        "fixed_values": {name: list(values) for name, values in FIXED_VALUES.items()},
        "providers": list(PROVIDER_HOSTS),
    }


@router.get("/source-names", response_model=dict[str, Any], dependencies=[Depends(require_feature("project_wizard"))])
def wizard_source_names(identity: Identity = Depends(current_identity)) -> dict[str, Any]:
    """Names of the local sources this installation offers the wizard. Never a path."""
    try:
        names = sorted(load_registry(os.environ))
    except RegistryError:
        names = []
    return {"names": names}


@router.get(
    "/source-overview",
    response_model=dict[str, Any],
    dependencies=[Depends(require_feature("project_wizard"))],
)
def wizard_source_overview(
    source_name: str = Query(min_length=1, max_length=63),
    branch: str | None = Query(default=None, max_length=128),
    identity: Identity = Depends(current_identity),
) -> dict[str, Any]:
    """Read-only: branches, recent commits, the last change, and the stacks and modules on one branch."""
    try:
        linked = load_registry(os.environ)
    except RegistryError as exc:
        raise HTTPException(status_code=400, detail="source registry is not available") from exc
    root = linked.get(source_name)
    if root is None:
        raise HTTPException(status_code=404, detail="unknown source name")
    try:
        return overview(root, branch)
    except OverviewError as exc:
        raise HTTPException(status_code=400, detail=exc.reason) from exc
    except WorkspaceError as exc:
        raise HTTPException(status_code=502, detail="the source could not be read") from exc


@router.get("", response_model=list[DraftSummaryOut])
def list_drafts(request: Request, identity: Identity = Depends(current_identity)) -> list[DraftSummaryOut]:
    with runtime_engine(request).connect() as conn:
        rows = conn.execute(
            select(project_drafts)
            .where(project_drafts.c.owner_user_id == identity.user_id)
            .order_by(project_drafts.c.updated_at.desc())
        ).all()
    return [_summary(row) for row in rows]


@router.post("", response_model=DraftOut, status_code=201)
def create_draft(
    body: DraftCreateIn,
    request: Request,
    identity: Identity = Depends(current_identity),
) -> DraftOut:
    _check_size(body.payload)
    with runtime_engine(request).begin() as conn:
        row = conn.execute(
            project_drafts.insert()
            .values(
                owner_user_id=identity.user_id,
                name=body.name.strip(),
                step=body.step,
                payload=body.payload,
                status="draft",
            )
            .returning(project_drafts)
        ).one()
    return _full(row)


@router.get("/{draft_id}", response_model=DraftOut)
def read_draft(
    draft_id: uuid.UUID,
    request: Request,
    identity: Identity = Depends(current_identity),
) -> DraftOut:
    with runtime_engine(request).connect() as conn:
        return _full(_owned(conn, draft_id, identity))


@router.put("/{draft_id}", response_model=DraftOut)
def save_draft(
    draft_id: uuid.UUID,
    body: DraftSaveIn,
    request: Request,
    identity: Identity = Depends(current_identity),
) -> DraftOut:
    _check_size(body.payload)
    with runtime_engine(request).begin() as conn:
        row = _owned(conn, draft_id, identity)
        if row.status == "created":
            raise HTTPException(status_code=409, detail=DRAFT_CREATED_DETAIL)
        values: dict[str, Any] = {"payload": body.payload, "updated_at": datetime.now().astimezone()}
        if body.name is not None:
            values["name"] = body.name.strip()
        if body.step is not None:
            values["step"] = body.step
        # The status condition is checked by the database under the row lock, so a create that commits while this save
        # waits makes the save return 0 rows, not overwrite the payload of the project it just created.
        updated = conn.execute(
            update(project_drafts)
            .where(
                project_drafts.c.id == draft_id,
                project_drafts.c.owner_user_id == identity.user_id,
                project_drafts.c.status != "created",
            )
            .values(**values)
            .returning(project_drafts)
        ).first()
        if updated is None:
            raise HTTPException(status_code=409, detail=DRAFT_CREATED_DETAIL)
    return _full(updated)


@router.post("/{draft_id}/validate", response_model=ValidationOut)
def validate(
    draft_id: uuid.UUID,
    request: Request,
    identity: Identity = Depends(current_identity),
) -> ValidationOut:
    with runtime_engine(request).connect() as conn:
        row = _owned(conn, draft_id, identity)
        # A draft that already created its project keeps its slug, so only a draft still to create is checked.
        slug_taken = row.status != "created" and _slug_in_use(conn, row.payload or {})
    payload = row.payload or {}
    report = validate_draft(payload)
    issues = blocking_issues(payload)
    if slug_taken:
        taken = Issue("project.slug", SLUG_TAKEN_MESSAGE)
        issues.append(taken)
        report[1]["status"] = "invalid"
        report[1]["issues"] = [*report[1]["issues"], taken.as_dict()]
    return ValidationOut(
        ready=not issues,
        steps={step: StepStatusOut(**data) for step, data in report.items()},
    )


def _repo_ref_from_url(url: str) -> str | None:
    """owner/name from an https repository URL, or None when the URL does not name one."""
    segments = [segment for segment in urlsplit(url).path.split("/") if segment]
    if len(segments) < 2:
        return None
    name = segments[1][:-4] if segments[1].endswith(".git") else segments[1]
    ref = f"{segments[0]}/{name}"
    try:
        check_repo_ref(ref)
    except ConnectionDetailError:
        return None
    return ref


def _not_recorded(reason: str, warning: str) -> tuple[dict[str, str], str]:
    return {"status": "not_recorded", "reason": reason}, warning


def _record_repository(
    conn: Connection, project_id: uuid.UUID, identity: Identity, payload: dict[str, Any]
) -> tuple[dict[str, str], str | None]:
    """Step 2 on create, on the same connection as the project: the `primary` GitHub connection, with its local source
    link when one was chosen. Returns (repository status, warning). A refused repository is reported, never stored
    partly: the project is still created, and the warning tells the user the repository was not saved."""
    git = payload.get("git") if isinstance(payload.get("git"), dict) else {}
    if git.get("provider") != "github":
        return _not_recorded(
            "provider_not_supported_yet",
            "The repository was not saved. This version stores only GitHub repositories; record this "
            "repository on the project once its provider is supported.",
        )
    ref = _repo_ref_from_url(str(git.get("repository_url") or ""))
    if ref is None:
        return _not_recorded(
            "invalid_repository_url",
            "The repository was not saved because its URL does not name owner/repository.",
        )
    branch = str(git.get("default_branch") or "main")
    try:
        check_default_branch(branch)
    except ConnectionDetailError:
        return _not_recorded(
            "invalid_default_branch", "The repository was not saved because its branch name is not valid."
        )
    source = str(git.get("source_name") or "") or None
    if source is not None:
        try:
            known = load_registry(os.environ)
        except RegistryError:
            known = {}
        if source not in known:
            source = None  # a name removed from the registry since the draft was saved is not linked
    conn.execute(
        repository_connections.insert().values(
            project_id=project_id,
            label="primary",
            provider="github",
            repo_ref=ref,
            default_branch=branch,
            credential_ref=None,
            source_name=source,
            status="unverified",
        )
    )
    record(
        conn,
        project_id=project_id,
        actor_type="user",
        actor_id=identity.login,
        action="repository.add",
        outcome="allowed",
        target_type="repository",
        target_id="primary",
        detail={"default_branch": branch, "via": "wizard", "source_linked": source is not None},
    )
    return {"status": "recorded"}, None


@router.post("/{draft_id}/create", response_model=dict[str, Any], status_code=201)
def create(
    draft_id: uuid.UUID,
    request: Request,
    identity: Identity = Depends(current_identity),
) -> dict[str, Any]:
    """One transaction: the project, its admin membership, its audit rows, the repository connection and the draft's
    status either all commit or none does. A failure leaves the draft as it was, so a retry is not answered 409."""
    engine = runtime_engine(request)
    if not identity.platform_admin:
        # The same refusal record the shared project route writes, so a denied wizard create is audited too.
        with engine.begin() as conn:
            record(
                conn,
                project_id=None,
                actor_type="user",
                actor_id=identity.login,
                action="access.denied",
                outcome="denied",
                target_type="project",
                target_id=None,
                detail={"permission": "create_project", "via": "wizard", "draft_id": str(draft_id)},
            )
        raise HTTPException(status_code=403, detail="not allowed for your role")
    try:
        with engine.begin() as conn:
            # The draft row is locked before its payload is read. A save that committed first is therefore the payload
            # this create uses, and a concurrent create queues here and then sees "created" and gets the 409.
            locked = conn.execute(
                select(project_drafts.c.status, project_drafts.c.payload)
                .where(project_drafts.c.id == draft_id, project_drafts.c.owner_user_id == identity.user_id)
                .with_for_update()
            ).first()
            if locked is None:
                raise HTTPException(status_code=404, detail="Not found")
            if locked.status == "created":
                raise HTTPException(status_code=409, detail=DRAFT_CREATED_DETAIL)
            payload = locked.payload or {}
            issues = blocking_issues(payload)
            if issues:
                raise HTTPException(
                    status_code=422,
                    detail={"ready": False, "issues": [issue.as_dict() for issue in issues]},
                )
            project = payload.get("project") or {}
            body = check_project_create(
                {
                    "slug": str(project.get("slug", "")).strip(),
                    "name": str(project.get("name", "")).strip(),
                    "description": str(project.get("description", "")).strip(),
                }
            )
            if conn.execute(select(projects.c.id).where(projects.c.slug == body.slug)).first() is not None:
                raise HTTPException(status_code=409, detail=PROJECT_SLUG_TAKEN_DETAIL)
            project_id = insert_project(conn, identity, body)
            repository, warning = _record_repository(conn, project_id, identity, payload)
            conn.execute(
                update(project_drafts)
                .where(project_drafts.c.id == draft_id)
                .values(status="created", project_slug=body.slug, updated_at=datetime.now().astimezone())
            )
    except IntegrityError as exc:
        # Only the unique slug constraint on projects means "taken". Any other integrity failure in this transaction
        # (the repository or audit rows) is a failed create, with nothing saved, and is not worded as a taken slug.
        if _is_slug_conflict(exc):
            raise HTTPException(status_code=409, detail=PROJECT_SLUG_TAKEN_DETAIL) from exc
        raise HTTPException(status_code=500, detail=PROJECT_NOT_CREATED_DETAIL) from exc
    targets, unmapped = suggest_targets(payload)
    return {
        "slug": body.slug,
        "draft_id": str(draft_id),
        "steps": STEP_TITLES,
        "repository": repository,
        "warning": warning,
        "suggested_targets": targets,
        "unmapped_environments": unmapped,
    }
