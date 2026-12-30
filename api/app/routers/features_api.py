"""Which optional features are on (D-035). The portal uses it to show or hide them. Each route checks its flag again."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from app.auth.identity import Identity, current_identity
from app.feature_flags import FEATURES, feature_enabled

router = APIRouter(prefix="/api/v1", tags=["features"])


@router.get("/features", response_model=dict[str, bool])
def features(request: Request, _: Identity = Depends(current_identity)) -> dict[str, bool]:
    return {name: feature_enabled(request, name) for name in FEATURES}
