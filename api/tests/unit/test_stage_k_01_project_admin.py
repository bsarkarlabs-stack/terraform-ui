"""Stage K, K-1 (built, on main): unit-tier checks for T-K-01 and T-K-02.

The database tier (api/tests/db/test_stage_k_project_admin.py) proves the full routes on PostgreSQL 16. This module
checks, without a database, the parts that do not need one:
- T-K-01: project creation by a caller who is not a platform admin is refused with 403, and the denial is audited
  before the answer, whatever the body contains.
- T-K-02: membership bodies accept only the fixed project roles and refuse every extra field (no platform_admin flag,
  no other project).

The non-admin and cross-project refusals on the member and connection routes run through require_project, which needs
the database. They are covered by the database tier, not here.
"""

from __future__ import annotations

from typing import Any, get_args

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.routers import project_admin_api as api
from tests.unit.test_stage_k_support import FakeEngine, identity, request_for, spy_audit


@pytest.fixture
def audit_calls(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    return spy_audit(monkeypatch)


FIXED_ROLES = ("viewer", "requester", "approver", "auditor", "admin")
REFUSED_ROLES: tuple[Any, ...] = (
    "platform_admin",
    "owner",
    "superuser",
    "Admin",
    "ADMIN",
    "",
    " admin",
    "member",
    None,
    1,
)
EXTRA_FIELDS: tuple[dict[str, Any], ...] = ({"platform_admin": True}, {"project_slug": "another-project"})


# --- T-K-01: project creation by a non-platform admin is refused and audited ---------------------------------------


@pytest.mark.parametrize(
    "body",
    [
        {"slug": "stage-k-unit", "name": "Nope"},
        {"slug": "stage-k-unit", "name": ""},  # the answer must not depend on the body being valid
        {"slug": "Not A Slug", "name": "x", "platform_admin": True},
        ["not", "an", "object"],
        None,
    ],
)
def test_stage_k_01_project_creation_by_a_non_platform_admin_is_403_and_audited_before_the_answer(
    audit_calls: list[dict[str, Any]], body: Any
) -> None:
    caller = identity("project-admin", platform_admin=False)

    with pytest.raises(HTTPException) as refused:
        api.create_project(request=request_for(FakeEngine()), raw=body, identity=caller)

    assert refused.value.status_code == 403
    assert len(audit_calls) == 1
    denial = audit_calls[0]
    assert denial["action"] == "access.denied"
    assert denial["outcome"] == "denied"
    assert denial["project_id"] is None
    assert denial["actor_id"] == "project-admin"
    assert denial["detail"] == {"permission": "create_project"}
    expected_target = body.get("slug") if isinstance(body, dict) else None
    assert denial["target_id"] == expected_target


# --- T-K-02: no self-add, and roles come only from the fixed list -------------------------------------------------


def test_stage_k_02_the_role_literal_is_exactly_the_fixed_project_role_list() -> None:
    assert set(get_args(api.PROJECT_ROLES)) == set(FIXED_ROLES)


@pytest.mark.parametrize("role", FIXED_ROLES)
def test_stage_k_02_each_fixed_role_is_accepted_on_add_and_on_change(role: str) -> None:
    assert api.MemberAddIn(login="new.user", role=role).role == role
    assert api.MemberRoleIn(role=role).role == role


@pytest.mark.parametrize("role", REFUSED_ROLES)
def test_stage_k_02_roles_outside_the_fixed_list_are_refused_on_add_and_on_change(role: Any) -> None:
    with pytest.raises(ValidationError):
        api.MemberAddIn(login="new.user", role=role)
    with pytest.raises(ValidationError):
        api.MemberRoleIn(role=role)


@pytest.mark.parametrize("extra", EXTRA_FIELDS, ids=["platform-flag", "other-project"])
def test_stage_k_02_extra_fields_cannot_smuggle_a_platform_flag_or_another_project(extra: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        api.MemberAddIn(login="new.user", role="viewer", **extra)
    with pytest.raises(ValidationError):
        api.MemberRoleIn(role="viewer", **extra)
