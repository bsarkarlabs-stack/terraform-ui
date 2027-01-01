"""AWS account references and their local profile mapping status (read only, flag aws_profile_status).

For each AWS account of the project: the read-role reference name, and whether this installation maps that reference
to a local AWS CLI profile. No credentials are read, no AWS call is made, and no profile name or path is returned.
"""

from __future__ import annotations

import os

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy import select

from app.auth.identity import runtime_engine
from app.auth.rbac import ProjectContext, require_project
from app.db.schema import aws_accounts
from app.feature_flags import require_feature
from app.integrations.aws_profile import profile_state

router = APIRouter(prefix="/api/v1/projects", tags=["projects"])


class AwsProfileItem(BaseModel):
    label: str
    environment: str
    read_role_ref: str | None
    profile_state: str


class AwsProfileStatusOut(BaseModel):
    accounts: list[AwsProfileItem]


@router.get(
    "/{slug}/aws-profile-status",
    response_model=AwsProfileStatusOut,
    dependencies=[Depends(require_feature("aws_profile_status"))],
)
def aws_profile_status(request: Request, ctx: ProjectContext = Depends(require_project("read"))) -> dict[str, list]:
    with runtime_engine(request).connect() as conn:
        rows = conn.execute(
            select(aws_accounts.c.label, aws_accounts.c.environment, aws_accounts.c.read_role_ref)
            .where(aws_accounts.c.project_id == ctx.project_id)
            .order_by(aws_accounts.c.label)
        ).all()
    items = [
        {
            "label": row.label,
            "environment": row.environment,
            "read_role_ref": row.read_role_ref,
            "profile_state": profile_state(row.read_role_ref, os.environ),
        }
        for row in rows
    ]
    return {"accounts": items}
