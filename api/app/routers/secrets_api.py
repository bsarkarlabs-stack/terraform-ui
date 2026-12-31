"""Write-only secret input and local MCP token rotation (I03-A).

The Lead mounts this router in `extensions.py`. Both features stay behind their flags: with the flag off
the route answers 404. Secret values are never returned. Rotation here is the C3 module only; it does
not change the live MCP bearer.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.auth.identity import Identity, current_identity
from app.auth.rbac import ProjectContext, require_project
from app.auth.token_rotation import rotate_mcp_token
from app.feature_flags import require_feature
from app.secrets.reference import list_references
from app.secrets.write_only import PayloadTooLargeError, ReferenceRefusedError, write_secret_value
from app.security.redaction import looks_like_secret

router = APIRouter(prefix="/api/v1", tags=["secrets"])


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SecretWriteIn(_Strict):
    reference: str = Field(min_length=1, max_length=128)
    value: str = Field(min_length=1)


class SecretWriteOut(BaseModel):
    fingerprint: str


class SecretRefOut(BaseModel):
    name: str
    fingerprint: str


class TokenRotateIn(_Strict):
    current: str = Field(min_length=1)


class TokenRotateOut(BaseModel):
    new_token: str
    old_agent_sessions_refused: bool


@router.post(
    "/projects/{slug}/secrets",
    response_model=SecretWriteOut,
    dependencies=[Depends(require_feature("secret_input"))],
)
def write_project_secret(
    slug: str,
    body: SecretWriteIn,
    _: ProjectContext = Depends(require_project("manage_project")),
) -> dict[str, str]:
    try:
        receipt = write_secret_value(reference=body.reference, value=body.value, project=slug)
    except PayloadTooLargeError:
        raise HTTPException(status_code=413, detail="payload too large") from None
    except ReferenceRefusedError:
        # Fixed text: the refused name is never echoed back.
        raise HTTPException(status_code=400, detail="invalid reference name") from None
    except ValueError:
        raise HTTPException(status_code=400, detail="invalid secret input") from None
    return receipt


@router.get(
    "/projects/{slug}/secrets",
    response_model=list[SecretRefOut],
    dependencies=[Depends(require_feature("secret_input"))],
)
def list_project_secrets(
    slug: str,
    _: ProjectContext = Depends(require_project("read")),
) -> list[dict[str, Any]]:
    return [{"name": item.name, "fingerprint": item.fingerprint} for item in list_references(project=slug)]


@router.post(
    "/platform/mcp-token/rotate",
    response_model=TokenRotateOut,
    dependencies=[Depends(require_feature("token_rotation"))],
)
def rotate_platform_mcp_token(
    body: TokenRotateIn,
    identity: Identity = Depends(current_identity),
) -> dict[str, Any]:
    if not identity.platform_admin:
        raise HTTPException(status_code=403, detail="not allowed for your role")
    if looks_like_secret(body.current):
        raise HTTPException(status_code=400, detail="invalid token input")
    try:
        result = rotate_mcp_token(current=body.current)
    except ValueError:
        raise HTTPException(status_code=403, detail="current token refused") from None
    return {
        "new_token": result.new_token,
        "old_agent_sessions_refused": result.old_agent_sessions_refused,
    }
