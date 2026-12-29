"""Only a project admin may remove a member (DELETE /api/v1/projects/{slug}/members/{login}).

No fix was needed: the route depends on require_project("manage_project"), and manage_project is held by the admin role
only. These tests pin that rule on the route itself, so a change to the route or to the permission table fails here.
The test needs no database: it reads the route's dependency and the permission table.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from app.auth.rbac import PERMISSIONS
from app.routers.project_admin_api import router

ROUTE_PATH = "/api/v1/projects/{slug}/members/{login}"
PROJECT_ROLES = ("viewer", "requester", "approver", "auditor", "admin")


def _remove_member_route() -> Any:
    matches = [
        route
        for route in router.routes
        if getattr(route, "path", None) == ROUTE_PATH and "DELETE" in getattr(route, "methods", set())
    ]
    assert len(matches) == 1, [getattr(route, "path", None) for route in router.routes]
    return matches[0]


def _required_permission(dependency: Callable[..., Any]) -> str:
    """The permission a require_project(...) dependency checks, read from its closure."""
    names = dependency.__code__.co_freevars
    cells = [cell.cell_contents for cell in (dependency.__closure__ or ())]
    return str(dict(zip(names, cells, strict=True))["permission"])


def test_remove_member_route_checks_the_manage_project_permission() -> None:
    route = _remove_member_route()

    permissions = [
        _required_permission(sub.call)
        for sub in route.dependant.dependencies
        if getattr(sub.call, "__qualname__", "").startswith("require_project.")
    ]

    assert permissions == ["manage_project"]


def test_manage_project_is_held_by_the_admin_role_only() -> None:
    assert PERMISSIONS["manage_project"] == frozenset({"admin"})


@pytest.mark.parametrize("role", [role for role in PROJECT_ROLES if role != "admin"])
def test_non_admin_project_roles_may_not_remove_members(role: str) -> None:
    assert role not in PERMISSIONS["manage_project"]


def test_project_admin_role_may_remove_members() -> None:
    assert "admin" in PERMISSIONS["manage_project"]
