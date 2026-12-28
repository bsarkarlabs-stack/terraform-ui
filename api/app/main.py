from __future__ import annotations

import os

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.requests import Request
from fastapi.responses import JSONResponse

from app.mcp_server import build_mcp, mcp_lifespan, mount_mcp
from app.routers import catalog, inventory, subnets
from app.services.activity import ActivityLog
from app.services.request_queue import RequestQueue
from app.services.workspace import Workspaces
from app.settings import McpSettings
from app.store.requests import InMemoryRequestStore, RequestStore, demo_records


def docs_enabled() -> bool:
    """API docs (Swagger, OpenAPI JSON) are on only for APP_ENV=local. Anything else fails closed."""
    return os.environ.get("APP_ENV", "production") == "local"


def create_app(settings: McpSettings | None = None, store: RequestStore | None = None) -> FastAPI:
    show_docs = docs_enabled()
    cfg = settings or McpSettings.from_env()
    if store is None:
        store = InMemoryRequestStore(demo_records() if cfg.seed_demo else [])
    queue = RequestQueue(
        store=store,
        workspaces=Workspaces(cfg.work_dir, cfg.source_repo),
        allowed_projects=cfg.projects,
        lease_ttl=cfg.lease_ttl,
    )
    mcp = build_mcp(queue, ActivityLog(cfg.work_dir))
    app = FastAPI(
        title="SBE Terraform Platform API",
        version="0.1.0",
        docs_url="/docs" if show_docs else None,
        redoc_url=None,
        openapi_url="/openapi.json" if show_docs else None,
        lifespan=mcp_lifespan(mcp),
    )
    app.include_router(inventory.router)
    app.include_router(subnets.router)
    app.include_router(catalog.router)
    mount_mcp(app, mcp, cfg.token)

    @app.get("/health", tags=["system"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.exception_handler(RequestValidationError)
    async def handle_bad_input(_: Request, exc: RequestValidationError) -> JSONResponse:
        # Bad input is a 400 with field names, never a 500 and never a stack trace (test S-05).
        errors: dict[str, str] = {}
        for item in exc.errors():
            loc = [str(part) for part in item.get("loc", ()) if part not in ("body", "query", "path")]
            errors[".".join(loc) or "request"] = str(item.get("msg", "invalid value"))
        return JSONResponse(status_code=400, content={"valid": False, "errors": errors})

    return app


app = create_app()
