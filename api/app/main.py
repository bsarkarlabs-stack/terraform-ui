from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from datetime import UTC, datetime, timedelta

from fastapi import Depends, FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.requests import Request
from fastapi.responses import JSONResponse
from sqlalchemy import Engine

from app.config import AppSettings, ConfigError
from app.db.engine import make_engine
from app.feature_flags import require_feature
from app.mcp_server import build_mcp, mcp_lifespan, mount_mcp, retry_validated_promotions
from app.routers import (
    agent_enrollments_api,
    agents_api,
    approvals_api,
    aws_profile_api,
    background_runs_api,
    catalog,
    events_api,
    extensions,
    features_api,
    instance_types_api,
    inventory_api,
    mcp_access_api,
    mcp_context_api,
    me_api,
    owner_config_api,
    platform_api,
    project_activation_api,
    project_admin_api,
    project_drafts_api,
    projects_api,
    projects_ec2_pilot_api,
    requests_api,
    runs_api,
    source_registry_api,
    source_stacks_api,
    subnets,
    validation_api,
)
from app.services.activity import ActivityLog
from app.services.background_runs import recover_interrupted
from app.services.inventory_scheduler import start_scheduler
from app.services.lifecycle_store import ValidationPipeline
from app.services.mcp_access import mcp_project_enabled
from app.services.request_queue import RequestQueue
from app.services.workspace import Workspaces
from app.services.workspace_binding import database_resolver
from app.services.workspace_validation import bound_validation
from app.settings import McpSettings
from app.startup_checks import run_startup_checks
from app.store.postgres_requests import PostgresRequestStore
from app.store.requests import InMemoryRequestStore, RequestStore, demo_records

logger = logging.getLogger(__name__)


def docs_enabled() -> bool:
    """API docs (Swagger, OpenAPI JSON) are on only for APP_ENV=local. Anything else fails closed."""
    return os.environ.get("APP_ENV", "production") == "local"


async def _sweep_loop(queue: RequestQueue, interval_seconds: float) -> None:
    """Recovery pass at startup (the first pass) and then on every interval (B.6). Errors are logged and the
    loop keeps running, so one bad pass cannot stop recovery."""
    while True:
        try:
            await asyncio.to_thread(queue.sweep_all)
        except Exception:
            logger.exception("recovery pass failed; retrying on the next interval")
        await asyncio.sleep(interval_seconds)


def _select_store(
    store: RequestStore | None,
    engine: Engine | None,
    base: AppSettings,
    cfg: McpSettings,
) -> RequestStore:
    """Persistent by default. Memory is used only when it is configured for a non-production environment.

    There is no silent fallback: with SBE_STORE=postgres and no database, startup fails."""
    if store is not None:
        return store  # injected explicitly (tests)
    if base.store == "memory":
        return InMemoryRequestStore(demo_records() if cfg.seed_demo and base.is_non_production else [])
    if engine is None:
        raise ConfigError("DATABASE_URL is required in persistent mode. Set SBE_STORE=memory only for local or test.")
    return PostgresRequestStore(engine, session_ttl=timedelta(hours=base.agent_session_hours))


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
    run_startup_checks(base, engine)
    chosen = _select_store(store, engine, base, cfg)
    # E03: with the persistent store, each claim resolves its own source and stack. H5: SBE_SOURCE_REPO is only the
    # local default of a project without a repository connection.
    resolver = None
    if engine is not None and isinstance(chosen, PostgresRequestStore):
        source_env = {
            "APP_ENV": os.environ.get("APP_ENV", ""),
            "SBE_SOURCE_REPO": cfg.source_repo or "",
            # D6: a repository's linked source is named in this registry file, so the claim resolver needs it.
            "SBE_SOURCE_REGISTRY_FILE": os.environ.get("SBE_SOURCE_REGISTRY_FILE", ""),
        }
        resolver = database_resolver(engine, source_env)
    workspaces = Workspaces(cfg.work_dir, cfg.source_repo, resolver)
    # Per-project MCP switch (0031): a project admin turns it on in the dashboard.
    # SBE_MCP_PROJECTS stays an optional extra list.
    durable = engine is not None and isinstance(chosen, PostgresRequestStore)
    mcp_enabled = mcp_project_enabled(engine) if durable and engine is not None else None
    queue = RequestQueue(
        store=chosen,
        workspaces=workspaces,
        allowed_projects=cfg.projects,
        lease_ttl=cfg.lease_ttl,
        max_attempts=base.max_attempts,
        heartbeat_timeout=base.heartbeat_timeout,
        project_enabled=mcp_enabled,
    )
    # Cursor-origin requests and project context need the database. Without it they are refused, not faked.
    # Stage F: a stored submit is validated and, on a pass, committed to the local req/<code> branch.
    validate = None
    if engine is not None and resolver is not None:
        pipeline = ValidationPipeline(
            engine,
            cfg.work_dir,
            max_attempts=base.max_attempts,
            promotion_root=workspaces.state_root / "promotion",
        )
        validate = bound_validation(pipeline, workspaces)
    mcp = build_mcp(
        queue,
        ActivityLog(cfg.work_dir),
        engine,
        session_ttl=timedelta(hours=base.agent_session_hours),
        validate=validate,
    )
    mcp_ctx = mcp_lifespan(mcp)

    @asynccontextmanager
    async def lifespan(app_: FastAPI) -> AsyncIterator[None]:
        if engine is not None and "background_runs" in base.features:
            # J01 restart rule: a background job still running from an earlier process is failed, never re-run.
            await asyncio.to_thread(recover_interrupted, engine, datetime.now(UTC))
        # F05 startup recovery: a Validated request without a local commit gets its promotion retried once.
        await asyncio.to_thread(retry_validated_promotions, queue, validate, engine)
        sweeper = asyncio.create_task(_sweep_loop(queue, base.sweep_interval.total_seconds()))
        # Scheduled discovery (D.8). Needs the database; SBE_DISCOVERY_MINUTES=0 disables it.
        scheduler = start_scheduler(engine, base.discovery_minutes) if engine is not None else None
        try:
            async with mcp_ctx(app_):
                yield
        finally:
            if scheduler is not None:
                scheduler.stop()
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
    # The work folder holds disposable clones and diff files. Only the diff endpoint reads it (C5-4).
    app.state.work_root = cfg.work_dir
    app.state.workspaces = workspaces
    app.state.queue = queue  # D-043: the withdraw route reaches the same queue the agents use.
    app.include_router(me_api.router)
    app.include_router(owner_config_api.router)
    app.include_router(subnets.router)
    app.include_router(catalog.router)
    app.include_router(projects_api.router)
    app.include_router(project_admin_api.router)
    app.include_router(requests_api.router)
    app.include_router(validation_api.router)
    app.include_router(platform_api.router)
    app.include_router(events_api.router)
    app.include_router(inventory_api.router)
    app.include_router(instance_types_api.router)
    app.include_router(agent_enrollments_api.router)
    app.include_router(mcp_access_api.router)
    app.include_router(source_stacks_api.router)
    app.include_router(source_registry_api.router)
    app.include_router(aws_profile_api.router)
    app.include_router(project_drafts_api.router)
    app.include_router(features_api.router)
    app.include_router(project_activation_api.router)
    # Each route of runs_api checks the simulated_apply flag itself (off answers 404).
    app.include_router(runs_api.router)
    # J01 background runs: each route checks the background_runs flag itself (off answers 404).
    app.include_router(background_runs_api.router)
    # E04 recovery timeline: off by default (D-035). The flag check here is the whole gate.
    app.include_router(agents_api.router, dependencies=[Depends(require_feature("agent_recovery"))])
    # Cursor-side context of a request (E02). Off answers 404.
    app.include_router(mcp_context_api.router, dependencies=[Depends(require_feature("cursor_context_panel"))])
    # EC2 pilot eligibility (H02). Each route checks the ec2_pilot flag itself.
    app.include_router(projects_ec2_pilot_api.router)
    # Saved-plan review and approval (G02). Each route checks the plan_and_approval flag itself (off answers 404).
    app.include_router(approvals_api.router)
    for router in extensions.ROUTERS:
        app.include_router(router)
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


_default_app: FastAPI | None = None


def __getattr__(name: str) -> FastAPI:
    """`uvicorn app.main:app` reads `app` once at startup. It is created then, not at import, so importing
    create_app (tests) does not need a database or the environment of a running server."""
    global _default_app
    if name != "app":
        raise AttributeError(name)
    if _default_app is None:
        _default_app = create_app()
    return _default_app
