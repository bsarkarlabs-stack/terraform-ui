"""Routers added by Laptop 2 (D-034). app/main.py mounts every router listed here, so main.py stays with Laptop 1.

Each router needs identity and project checks like any other. A route of an unfinished feature also needs
`require_feature` (app/feature_flags.py).
"""

from __future__ import annotations

from fastapi import APIRouter

from app.routers.client_lifecycle_api import router as client_lifecycle_router
from app.routers.connections_api import router as connections_router
from app.routers.identity_fake_api import router as identity_fake_router
from app.routers.onboarding_edit_api import router as onboarding_edit_router
from app.routers.secrets_api import router as secrets_router

ROUTERS: tuple[APIRouter, ...] = (
    secrets_router,
    connections_router,
    client_lifecycle_router,
    identity_fake_router,
    onboarding_edit_router,
)
