"""The signed-in caller (C2-3). The portal uses it to show or hide platform-only actions. The API enforces the
rule again on every write, so this answer is for display only."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.auth.identity import Identity, current_identity

router = APIRouter(prefix="/api/v1", tags=["me"])


class MeOut(BaseModel):
    login: str
    platform_admin: bool


@router.get("/me", response_model=MeOut)
def me(identity: Identity = Depends(current_identity)) -> dict[str, Any]:
    return {"login": identity.login, "platform_admin": identity.platform_admin}
