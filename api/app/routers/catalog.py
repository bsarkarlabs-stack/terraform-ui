"""Catalog endpoints (dynamic catalog, T-1.14 and T-1.15). Read-only: no request is created here."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from app.auth.identity import Identity, current_identity
from app.registry.catalog import CatalogError, pinned_catalog
from app.schemas.catalog import CatalogItemOut, CatalogListOut, ResourceFormOut

router = APIRouter(prefix="/api/v1/catalog", tags=["catalog"])


@router.get("/resources", response_model=CatalogListOut)
def list_resources(
    state: Literal["discovered", "enabled", "blocked"] | None = Query(default=None),
    identity: Identity = Depends(current_identity),
) -> CatalogListOut:
    catalog = pinned_catalog()
    items = [
        CatalogItemOut(
            resource_type=item.resource_type,
            state=item.state,
            description=item.description,
            required=list(item.required),
            argument_count=item.argument_count,
            nested_block_count=item.nested_block_count,
        )
        for item in catalog.items(state)
    ]
    return CatalogListOut(provider_version=catalog.provider_version, items=items)


@router.get("/resources/{resource_type}/form", response_model=ResourceFormOut)
def resource_form(resource_type: str, identity: Identity = Depends(current_identity)) -> ResourceFormOut:
    try:
        data = pinned_catalog().form(resource_type)
    except CatalogError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    return ResourceFormOut(**data)
