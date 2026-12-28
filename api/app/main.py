from __future__ import annotations

import os

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.requests import Request
from fastapi.responses import JSONResponse

from app.mcp_server import build_mcp, mcp_lifespan, mount_mcp
from app.routers import inventory, subnets


def docs_enabled() -> bool:
    """API docs (Swagger, OpenAPI JSON) are on only for APP_ENV=local. Anything else fails closed."""
    return os.environ.get("APP_ENV", "production") == "local"


def create_app() -> FastAPI:
    show_docs = docs_enabled()
    mcp = build_mcp()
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
    mount_mcp(app, mcp)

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
