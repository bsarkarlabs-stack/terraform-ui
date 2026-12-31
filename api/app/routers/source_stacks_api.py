"""Detected Terraform stacks in the configured source, for the mapping screen (read-only, D-031 read permission).

The response never includes the source path. A stack is a folder that discovery accepts as a root stack (see
app.discovery.terraform_source._is_root_stack), at the repository root or in a named folder. When none is found, or the
source cannot be read, the response carries guidance: the supported layouts, an example, and the corrective steps.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.auth.identity import runtime_engine
from app.auth.rbac import ProjectContext, require_project
from app.db.schema import stacks, targets
from app.discovery.terraform_source import discover_terraform_source
from app.services.inventory import project_source_root

router = APIRouter(prefix="/api/v1/projects", tags=["projects"])

ROOT_DIR = "."
ROOT_LABEL = "Repository root"


class DetectedStack(BaseModel):
    source_dir: str
    label: str
    mapped_to: list[str] = Field(default_factory=list)


class GuidanceLayout(BaseModel):
    name: str
    example: str


class SourceGuidance(BaseModel):
    reason: str
    layouts: list[GuidanceLayout]
    steps: list[str]


class SourceStacksOut(BaseModel):
    configured: bool
    stacks: list[DetectedStack]
    guidance: SourceGuidance | None = None


def _layouts() -> list[GuidanceLayout]:
    return [
        GuidanceLayout(
            name="Repository root: the stack sits at the top of the repository",
            example="main.tf\nvariables.tf\noutputs.tf",
        ),
        GuidanceLayout(
            name="Named folders: one folder per stack",
            example="network/main.tf\napp/main.tf\ndatabase/main.tf",
        ),
    ]


_RULE = (
    "Each stack folder needs its own main.tf, and that main.tf must declare a terraform block with "
    "required_providers or a backend, or a provider block."
)


def _guidance(reason: str, *, unreadable: bool = False) -> SourceGuidance:
    steps = [
        _RULE,
        "Keep folder names plain: letters, numbers, dashes and underscores. Names that look like secrets are refused.",
        "Save the Terraform files in the source, then reload this page to see the detected stacks.",
    ]
    if unreadable:
        steps.insert(
            0,
            "The linked source must be a local folder that the server can read. "
            "Ask the platform administrator to check it.",
        )
    return SourceGuidance(reason=reason, layouts=_layouts(), steps=steps)


@router.get("/{slug}/source-stacks", response_model=SourceStacksOut)
def source_stacks(
    request: Request,
    ctx: ProjectContext = Depends(require_project("read")),
) -> SourceStacksOut:
    # The same resolver the workspace claim uses (project_source_root), so a folder listed here is one a claim can open.
    # A project with a repository connection has no linked source yet (decision D6), and is reported as not configured.
    engine = runtime_engine(request)
    root = project_source_root(engine, ctx.project_id)
    if root is None:
        return SourceStacksOut(
            configured=False,
            stacks=[],
            guidance=_guidance(
                "No Terraform source is linked to this project yet. A connected repository needs a linked source "
                "before its stacks can be detected.",
                unreadable=True,
            ),
        )
    try:
        discovered = discover_terraform_source(root)
    except (ValueError, NotADirectoryError):
        return SourceStacksOut(
            configured=True,
            stacks=[],
            guidance=_guidance("The linked Terraform source cannot be read.", unreadable=True),
        )

    with engine.connect() as conn:
        rows = conn.execute(
            select(stacks.c.source_dir, targets.c.key)
            .join(targets, targets.c.id == stacks.c.target_id)
            .where(stacks.c.project_id == ctx.project_id, targets.c.project_id == ctx.project_id)
            .order_by(stacks.c.source_dir, targets.c.key)
        ).all()
    mapped: dict[str, list[str]] = {}
    for row in rows:
        mapped.setdefault(row.source_dir, []).append(row.key)

    found = [
        DetectedStack(
            source_dir=stack,
            label=ROOT_LABEL if stack == ROOT_DIR else stack,
            mapped_to=mapped.get(stack, []),
        )
        for stack in sorted(discovered.stacks)
    ]
    if not found:
        return SourceStacksOut(
            configured=True,
            stacks=[],
            guidance=_guidance("No Terraform stack was found in the configured source."),
        )
    return SourceStacksOut(configured=True, stacks=found, guidance=None)
