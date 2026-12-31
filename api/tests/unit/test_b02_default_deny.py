"""B02 default deny, checked without PostgreSQL and without importing app.main (app.main pulls in hcl2 -> regex,
which is blocked on the Windows host).

The router modules are read with the AST, never imported. Covers:
- every route under app/routers has an auth dependency, or is on the explicit allowlist (only /health);
- the identity-only routes keep their current_identity dependency (checked by name, not allowlisted);
- AppSettings refuses the local test identity outside APP_ENV=local;
- every require_feature name used by the routers exists in FEATURES.
"""

from __future__ import annotations

import ast
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from app.config import AppSettings, ConfigError
from app.feature_flags import FEATURES

API_ROOT = Path(__file__).resolve().parents[2]
ROUTERS_DIR = API_ROOT / "app" / "routers"
MAIN_FILE = API_ROOT / "app" / "main.py"
ROUTE_METHODS = frozenset({"get", "post", "put", "patch", "delete", "api_route", "websocket"})
AUTH_NAMES = frozenset({"require_project", "current_identity", "require_feature"})

# Routes outside app/routers that answer without a dependency. Nothing else may be unauthenticated.
ALLOWLIST: dict[str, str] = {
    "/health": "GET /health in app/main.py: liveness probe, returns a fixed status and no project data",
}

# Identity-only routes (no project slug in the path). They are not allowlisted: each must keep current_identity in its
# signature, so removing the dependency fails this test.
IDENTITY_ONLY: dict[tuple[str, str], str] = {
    ("me_api.py", "me"): "GET /api/v1/me: the caller's own login and platform_admin flag",
    ("features_api.py", "features"): "GET /api/v1/features: flag names and on/off values",
    ("catalog.py", "list_resources"): "GET /api/v1/catalog/resources: resource catalog, no project data",
    ("catalog.py", "resource_form"): "GET /api/v1/catalog/resources/{type}/form: form shape, no project data",
    ("owner_config_api.py", "owner_config"): "GET /api/v1/owner-config: owner facts with their review status",
    ("projects_api.py", "list_projects"): "GET /api/v1/projects: only projects where the caller has a membership",
    ("project_admin_api.py", "create_project"): "POST /api/v1/projects: platform admins only, checked in the handler",
    ("secrets_api.py", "rotate_platform_mcp_token"): "POST /api/v1/platform/mcp-token/rotate: platform admin only",
}


def _module(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def _names(node: ast.AST) -> set[str]:
    return {child.id for child in ast.walk(node) if isinstance(child, ast.Name)}


def _route_inventory() -> list[dict[str, Any]]:
    """One entry per route handler in app/routers, with the auth markers found for it."""
    routes: list[dict[str, Any]] = []
    for path in sorted(ROUTERS_DIR.glob("*.py")):
        tree = _module(path)
        # Module-level aliases such as `_manage = require_project("manage_project")` carry the marker too.
        aliases: set[str] = set()
        for node in tree.body:
            if isinstance(node, ast.Assign) and _names(node.value) & AUTH_NAMES:
                aliases |= {t.id for t in node.targets if isinstance(t, ast.Name)}
        markers_all = AUTH_NAMES | aliases
        router_level = any(
            isinstance(node, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == "router" for t in node.targets)
            and isinstance(node.value, ast.Call)
            and any(kw.arg == "dependencies" and _names(kw.value) & AUTH_NAMES for kw in node.value.keywords)
            for node in tree.body
        )
        for node in tree.body:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for dec in node.decorator_list:
                if not (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute)):
                    continue
                if dec.func.attr not in ROUTE_METHODS:
                    continue
                signature: set[str] = set()
                for default in [*node.args.defaults, *node.args.kw_defaults]:
                    if default is not None:
                        signature |= _names(default)
                for arg in [*node.args.args, *node.args.kwonlyargs]:
                    if arg.annotation is not None:
                        signature |= _names(arg.annotation)
                body: set[str] = set()
                for stmt in node.body:
                    body |= _names(stmt)
                route_path = dec.args[0].value if dec.args and isinstance(dec.args[0], ast.Constant) else ""
                routes.append(
                    {
                        "file": path.name,
                        "name": node.name,
                        "method": dec.func.attr.upper(),
                        "path": str(route_path),
                        "signature": signature & markers_all,
                        "decorator": _names(dec) & AUTH_NAMES,
                        "body": body & markers_all,
                        "router_level": router_level,
                    }
                )
    return routes


def _is_covered(route: dict[str, Any]) -> bool:
    return bool(route["signature"] or route["decorator"] or route["body"] or route["router_level"])


def test_inventory_is_not_empty() -> None:
    # A parser that finds nothing would pass every other check, so the floor is asserted first.
    assert len(_route_inventory()) >= 50


def test_every_router_route_has_an_auth_dependency_or_allowlist_entry() -> None:
    uncovered = [f"{r['method']} {r['file']}:{r['name']} {r['path']}" for r in _route_inventory() if not _is_covered(r)]
    assert uncovered == [], "routes without an auth dependency: " + ", ".join(uncovered)


def test_allowlist_holds_only_health_and_it_is_defined_in_main() -> None:
    assert set(ALLOWLIST) == {"/health"}
    router_paths = {r["path"] for r in _route_inventory()}
    assert "/health" not in router_paths  # the allowlist never hides a router route
    defined = [
        node
        for node in ast.walk(_module(MAIN_FILE))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "get"
        and node.args
        and isinstance(node.args[0], ast.Constant)
        and node.args[0].value == "/health"
    ]
    assert defined, "the /health allowlist entry points at a route that app/main.py no longer defines"


def test_identity_only_routes_keep_current_identity_and_take_no_project() -> None:
    routes = {(r["file"], r["name"]): r for r in _route_inventory()}
    for key, reason in IDENTITY_ONLY.items():
        assert reason, key
        route = routes.get(key)
        assert route is not None, f"{key} is listed as identity-only but no longer exists"
        assert "current_identity" in route["signature"], f"{key} lost its current_identity dependency"
        assert "{slug}" not in route["path"], f"{key} takes a project slug, so it is not identity-only"


@pytest.mark.parametrize("app_env", ["production", "test", "staging"])
def test_local_test_identity_is_refused_outside_local(app_env: str) -> None:
    settings = AppSettings(
        app_env=app_env,
        database_url=None,
        auth_mode="local_test",
        dev_user_login="local-owner",
        heartbeat_timeout=timedelta(seconds=120),
        sweep_interval=timedelta(seconds=15),
    )
    with pytest.raises(ConfigError, match="APP_ENV=local"):
        settings.validate()


def test_local_test_identity_is_allowed_only_in_local() -> None:
    settings = AppSettings(
        app_env="local",
        database_url=None,
        auth_mode="local_test",
        dev_user_login="local-owner",
        heartbeat_timeout=timedelta(seconds=120),
        sweep_interval=timedelta(seconds=15),
    )
    settings.validate()  # no error: the positive case proves the refusal above is not a blanket failure


def _feature_names_in_routers() -> set[str]:
    names: set[str] = set()
    for path in sorted(ROUTERS_DIR.glob("*.py")):
        for node in ast.walk(_module(path)):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            called = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else ""
            if called != "require_feature":
                continue
            assert node.args and isinstance(node.args[0], ast.Constant), f"{path.name}: require_feature needs a literal"
            assert isinstance(node.args[0].value, str), f"{path.name}: require_feature needs a string"
            names.add(node.args[0].value)
    return names


def test_every_required_feature_is_defined() -> None:
    used = _feature_names_in_routers()
    assert used, "no require_feature use was found in app/routers (the check would be vacuous)"
    unknown = sorted(used - FEATURES.keys())
    assert unknown == [], f"require_feature names missing from FEATURES: {unknown}"
