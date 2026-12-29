"""Regional instance type reference catalog, search (GAP-6 rework, owner approval in docs/decisions.md).

GET /api/v1/projects/{slug}/instance-types?region=us-east-1&q=t3&page=1&page_size=25
- Read permission of the project (viewer and up). Another project's slug is 404.
- The catalog is read-only here. It is refreshed by discovery runs, at most once per 24 hours per region.
- Search is case-insensitive over the name and the family. Default page 25, maximum 100. Bad input is a 400.
"""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel

from app.auth.identity import runtime_engine
from app.auth.rbac import ProjectContext, require_project
from app.integrations.aws_discovery import DiscoveryConfigError, validate_region
from app.services.instance_type_catalog import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE, search_catalog

router = APIRouter(prefix="/api/v1/projects", tags=["instance-types"])


class CatalogItemOut(BaseModel):
    name: str
    family: str
    current_generation: bool
    stale: bool
    observed_at: datetime


class CatalogPageOut(BaseModel):
    region: str
    status: str
    refreshed_at: datetime | None
    page: int
    page_size: int
    total: int
    items: list[CatalogItemOut]


@router.get("/{slug}/instance-types", response_model=CatalogPageOut)
def list_instance_types(
    request: Request,
    region: str = Query(min_length=1, max_length=64),
    q: str | None = Query(default=None, max_length=64),
    page: int = Query(default=1, ge=1, le=100000),
    page_size: int = Query(default=DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE),
    ctx: ProjectContext = Depends(require_project("read")),
) -> CatalogPageOut:
    try:
        validate_region(region)
    except DiscoveryConfigError as exc:
        raise HTTPException(
            status_code=400,
            detail={"field": "region", "reason": "must look like an AWS region name"},
        ) from exc
    engine = runtime_engine(request)
    with engine.connect() as conn:
        result = search_catalog(
            conn,
            region,
            query=(q.strip() or None) if q is not None else None,
            page=page,
            page_size=page_size,
        )
    return CatalogPageOut(
        region=result.region,
        status=result.status,
        refreshed_at=result.refreshed_at,
        page=result.page,
        page_size=result.page_size,
        total=result.total,
        items=[
            CatalogItemOut(
                name=item.name,
                family=item.family,
                current_generation=item.current_generation,
                stale=item.stale,
                observed_at=item.observed_at,
            )
            for item in result.items
        ],
    )
