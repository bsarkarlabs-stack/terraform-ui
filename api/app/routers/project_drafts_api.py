"""Create Project wizard: saved drafts, validation and creation (feature project_wizard, off answers 404).

A draft belongs to its creator. Other users get 404 for it, whatever their role. Saving never creates a project.
Creating a project needs the platform admin right (the same rule as POST /api/v1/projects), and every validated step
must pass first. The project row is written by the existing create route, so its rules and audit apply unchanged.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, update

from app.auth.identity import Identity, current_identity, runtime_engine
from app.db.schema import project_drafts, projects
from app.feature_flags import require_feature
from app.routers.project_admin_api import _refuse_account_ids, create_project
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
    validate_draft,
)

router = APIRouter(
    prefix="/api/v1/project-drafts",
    tags=["projects"],
    dependencies=[Depends(require_feature("project_wizard"))],
)

MAX_PAYLOAD_BYTES = 64 * 1024
# Fixed 409 texts. The web action matches them to its own wording; the text is never shown as it is.
DRAFT_CREATED_DETAIL = "This draft already created its project."
PROJECT_SLUG_TAKEN_DETAIL = "A project with this slug already exists."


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
        updated = conn.execute(
            update(project_drafts).where(project_drafts.c.id == draft_id).values(**values).returning(project_drafts)
        ).one()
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


@router.post("/{draft_id}/create", response_model=dict[str, Any], status_code=201)
def create(
    draft_id: uuid.UUID,
    request: Request,
    identity: Identity = Depends(current_identity),
) -> dict[str, Any]:
    if not identity.platform_admin:
        raise HTTPException(status_code=403, detail="not allowed for your role")
    with runtime_engine(request).connect() as conn:
        row = _owned(conn, draft_id, identity)
    if row.status == "created":
        raise HTTPException(status_code=409, detail=DRAFT_CREATED_DETAIL)
    issues = blocking_issues(row.payload or {})
    if issues:
        raise HTTPException(
            status_code=422,
            detail={"ready": False, "issues": [issue.as_dict() for issue in issues]},
        )
    project = (row.payload or {}).get("project") or {}
    try:
        created = create_project(
            request=request,
            raw={
                "slug": str(project.get("slug", "")).strip(),
                "name": str(project.get("name", "")).strip(),
                "description": str(project.get("description", "")).strip(),
            },
            identity=identity,
        )
    except HTTPException as exc:
        # The shared route answers 409 for a taken slug. Only the draft's own refusal is worded for the draft.
        if exc.status_code == 409:
            raise HTTPException(status_code=409, detail=PROJECT_SLUG_TAKEN_DETAIL) from exc
        raise
    with runtime_engine(request).begin() as conn:
        conn.execute(
            update(project_drafts)
            .where(project_drafts.c.id == draft_id)
            .values(status="created", project_slug=created.slug, updated_at=datetime.now().astimezone())
        )
    return {"slug": created.slug, "draft_id": str(draft_id), "steps": STEP_TITLES}
