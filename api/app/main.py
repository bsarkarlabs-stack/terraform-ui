from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.requests import Request
from fastapi.responses import JSONResponse
from sqlalchemy import Engine

from app.config import AppSettings
from app.db.engine import make_engine
from app.mcp_server import build_mcp, mcp_lifespan, mount_mcp
from app.routers import catalog, events_api, inventory, platform_api, projects_api, requests_api, subnets
from app.services.activity import ActivityLog
from app.services.request_queue import RequestQueue
from app.services.workspace import Workspaces
from app.settings import McpSettings
from app.store.postgres_requests import PostgresRequestStore
from app.store.requests import InMemoryRequestStore, RequestStore, demo_records


def docs_enabled() -> bool:
    """API docs (Swagger, OpenAPI JSON) are on only for APP_ENV=local. Anything else fails closed."""
    return os.environ.get("APP_ENV", "production") == "local"


logger = logging.getLogger(__name__)


async def _sweep_loop(queue: RequestQueue, interval_seconds: float) -> None:
    """Recover expired leases at startup (first pass) and then on every interval (B.6). Errors are logged and
    the loop keeps running, so one bad pass cannot stop recovery."""
    while True:
        try:
            await asyncio.to_thread(queue.sweep_all)
        except Exception:
            logger.exception("lease sweep failed; retrying on the next interval")
        await asyncio.sleep(interval_seconds)


def create_app(
    settings: McpSettings | None = None,
    store: RequestStore | None = None,
    app_settings: AppSettings | None = None,
    engine: Engine | None = None,
) -> FastAPI:
    show_docs = docs_enabled()
    cfg = settings or McpSettings.from_env()
    # Fails at startup for an unsafe configuration (for example local_test outside APP_ENV=local).
    base = app_settings or AppSettings.from_env()
    base.validate()
    if engine is None and base.database_url:
        engine = make_engine(base.database_url)
    if store is None:
        # With a database, requests are persistent (B.4). Without one (unit tests), the in-memory store is used.
        store = (
            PostgresRequestStore(engine)
            if engine is not None
            else InMemoryRequestStore(demo_records() if cfg.seed_demo else [])
        )
    queue = RequestQueue(
        store=store,
        workspaces=Workspaces(cfg.work_dir, cfg.source_repo),
        allowed_projects=cfg.projects,
        lease_ttl=cfg.lease_ttl,
    )
    mcp = build_mcp(queue, ActivityLog(cfg.work_dir))
    mcp_ctx = mcp_lifespan(mcp)

    @asynccontextmanager
    async def lifespan(app_: FastAPI) -> AsyncIterator[None]:
        sweeper = asyncio.create_task(_sweep_loop(queue, base.sweep_interval.total_seconds()))
        try:
            async with mcp_ctx(app_):
                yield
        finally:
            sweeper.cancel()
            with suppress(asyncio.CancelledError):
                await sweeper

    app = FastAPI(
        title="SBE Terraform Platform API",
        version="0.1.0",
        docs_url="/docs" if show_docs else None,
        redoc_url=None,
        openapi_url="/openapi.json" if show_docs else None,
        lifespan=lifespan,
    )
    app.state.app_settings = base
    app.state.engine = engine
    app.include_router(inventory.router)
    app.include_router(subnets.router)
    app.include_router(catalog.router)
    app.include_router(projects_api.router)
    app.include_router(requests_api.router)
    app.include_router(platform_api.router)
    app.include_router(events_api.router)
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
