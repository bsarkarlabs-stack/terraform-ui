"""Owner-level placeholder facts, read only (dev-14). The settings page fetches them to show each value with its
status (PLACEHOLDER-OWNER-REVIEW until the owner confirms it). Platform admins only; nothing here is writable."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from app.auth.identity import Identity, current_identity
from app.config import AppSettings

router = APIRouter(prefix="/api/v1", tags=["owner-config"])


class OwnerValueOut(BaseModel):
    value: str
    status: str


class OwnerMembershipOut(BaseModel):
    github_login: OwnerValueOut
    role: OwnerValueOut


class OwnerConfigOut(BaseModel):
    idp_name: OwnerValueOut
    team: OwnerValueOut
    github_logins: list[OwnerValueOut]
    membership: list[OwnerMembershipOut]
    approvers: list[OwnerValueOut]
    automation_repo: OwnerValueOut


@router.get("/owner-config", response_model=OwnerConfigOut)
def owner_config(request: Request, identity: Identity = Depends(current_identity)) -> dict[str, Any]:
    if not identity.platform_admin:
        raise HTTPException(status_code=403, detail="not allowed for your role")
    settings: AppSettings = request.app.state.app_settings
    return settings.owner.public()
