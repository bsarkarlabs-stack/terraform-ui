"""GAP-1 and GAP-3 over HTTP on real PostgreSQL 16 (architecture review, 29 Dec 2026).

GAP-1: a project administrator creates targets and stacks. The route is project scoped (another project's slug is 404),
a target key and a stack folder are unique per project and target, a state key is unique per project (GAP-4), and a
stack's folder must be a root stack of the verified Terraform source (files only, no subprocess, no state).
GAP-3: the role reference of an AWS account is validated at insert. Name format only: an ARN and a 12-digit account ID
are refused, and the refusal never echoes the value.

The source is a temporary copy written by the test (two root stacks and one plain module). No AWS call, no git process.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, Table, func, select

from app.db.schema import audit_events, aws_accounts, stacks, targets
from tests.db.stage_b_support import make_project, make_user
from tests.db.test_stage_c_api import _client

ROOT_STACKS = ("stacks/network", "stacks/app")
STACK_MAIN = 'provider "aws" {\n  region = "eu-west-1"\n}\n'


@dataclass
class _Ctx:
    engine: Engine
    client: TestClient
    project: dict[str, Any]


def _source(tmp_path: Path) -> Path:
    """A fake source: two root stacks (main.tf with a provider block) and a module folder that is not a stack."""
    root = tmp_path / "source"
    for stack in ROOT_STACKS:
        (root / stack).mkdir(parents=True)
        (root / stack / "main.tf").write_text(STACK_MAIN, encoding="utf-8")
    (root / "modules" / "net").mkdir(parents=True)
    (root / "modules" / "net" / "main.tf").write_text('resource "aws_vpc" "main" {}\n', encoding="utf-8")
    return root


def _count(engine: Engine, table: Table, project_id: uuid.UUID) -> int:
    with engine.begin() as conn:
        return int(
            conn.execute(select(func.count()).select_from(table).where(table.c.project_id == project_id)).scalar_one()
        )


def _account(engine: Engine, project_id: uuid.UUID, label: str = "uat-acct") -> None:
    with engine.begin() as conn:
        conn.execute(
            aws_accounts.insert().values(
                project_id=project_id,
                label=label,
                environment="uat",
                account_ref="acct-ref-uat",
                connection_status="unverified",
                status="active",
            )
        )


def _refused_field(response: Any) -> str | None:
    """The field a refusal names: a domain refusal (detail.field) or a body validation error (errors key)."""
    payload = response.json()
    if isinstance(payload.get("detail"), dict):
        return str(payload["detail"]["field"])
    errors = payload.get("errors")
    return next(iter(errors)) if isinstance(errors, dict) and errors else None


def _target_body(**overrides: str) -> dict[str, str]:
    body = {
        "key": "uat-east",
        "label": "UAT East",
        "aws_account_label": "uat-acct",
        "environment": "uat",
        "region_label": "us-east-1",
    }
    body.update(overrides)
    return body


def _stack_body(**overrides: str) -> dict[str, str]:
    body = {"target_key": "uat-east", "source_dir": "stacks/network"}
    body.update(overrides)
    return body


@pytest.fixture
def ctx(app_engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> _Ctx:
    """A project with one account and an admin who is a member of it. SBE_SOURCE_REPO points at the fake source."""
    project = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    _account(app_engine, project["id"])
    monkeypatch.setenv("SBE_SOURCE_REPO", str(_source(tmp_path)))
    return _Ctx(engine=app_engine, client=_client(tmp_path, app_engine, admin["login"]), project=project)


def _with_target(ctx: _Ctx) -> None:
    response = ctx.client.post(f"/api/v1/projects/{ctx.project['slug']}/targets", json=_target_body())
    assert response.status_code == 201, response.text


# --- GAP-1: targets -----------------------------------------------------------------------------------------------


def test_gap1_admin_creates_a_target_in_the_project(ctx: _Ctx) -> None:
    response = ctx.client.post(f"/api/v1/projects/{ctx.project['slug']}/targets", json=_target_body())

    assert response.status_code == 201, response.text
    assert response.json() == {
        "key": "uat-east",
        "label": "UAT East",
        "environment": "uat",
        "environment_name": "uat-east",
        "region_label": "us-east-1",
        "status": "active",
    }
    assert _count(ctx.engine, targets, ctx.project["id"]) == 1


def test_gap1_a_duplicate_target_name_in_the_project_is_a_conflict(ctx: _Ctx) -> None:
    path = f"/api/v1/projects/{ctx.project['slug']}/targets"
    assert ctx.client.post(path, json=_target_body()).status_code == 201

    response = ctx.client.post(path, json=_target_body())

    assert response.status_code == 409
    assert response.json()["detail"] == "A target with this key already exists."


@pytest.mark.parametrize(
    ("override", "field"),
    [
        ({"aws_account_label": "no-such-account"}, "aws_account_label"),
        ({"region_label": "mock-region"}, "region_label"),
        ({"region_label": "arn:fake:ec2:us-east-1"}, "region_label"),
        ({"key": "Not A Key"}, "key"),
        ({"environment": "dev"}, "environment"),
        ({"branch": "a..b"}, "default_branch"),
    ],
)
def test_gap1_a_target_with_an_unknown_account_or_a_bad_value_is_refused(
    ctx: _Ctx, override: dict[str, str], field: str
) -> None:
    response = ctx.client.post(f"/api/v1/projects/{ctx.project['slug']}/targets", json=_target_body(**override))

    assert response.status_code == 400
    assert _refused_field(response) == field
    assert _count(ctx.engine, targets, ctx.project["id"]) == 0


def test_gap1_a_target_creation_by_a_non_admin_member_is_forbidden(
    app_engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = make_project(app_engine)
    requester = make_user(app_engine, project, "requester")
    _account(app_engine, project["id"])
    monkeypatch.setenv("SBE_SOURCE_REPO", str(_source(tmp_path)))
    client = _client(tmp_path, app_engine, requester["login"])

    response = client.post(f"/api/v1/projects/{project['slug']}/targets", json=_target_body())

    assert response.status_code == 403
    assert _count(app_engine, targets, project["id"]) == 0


def test_gap1_a_target_for_another_project_is_not_found_and_not_written(ctx: _Ctx) -> None:
    """The caller is admin of this project only. Posting to another project's slug is 404 (scoping, not 403)."""
    other = make_project(ctx.engine)
    _account(ctx.engine, other["id"])

    response = ctx.client.post(f"/api/v1/projects/{other['slug']}/targets", json=_target_body())

    assert response.status_code == 404
    assert _count(ctx.engine, targets, other["id"]) == 0


# --- GAP-1: stacks ------------------------------------------------------------------------------------------------


def test_gap1_admin_creates_a_stack_for_a_root_stack_of_the_source(ctx: _Ctx) -> None:
    _with_target(ctx)

    response = ctx.client.post(
        f"/api/v1/projects/{ctx.project['slug']}/stacks",
        json=_stack_body(state_key_ref="state-network"),
    )

    assert response.status_code == 201, response.text
    assert response.json() == {
        "target_key": "uat-east",
        "source_dir": "stacks/network",
        "state_key_ref": "state-network",
        "status": "active",
        "depends_on": None,
    }
    assert _count(ctx.engine, stacks, ctx.project["id"]) == 1


@pytest.mark.parametrize(
    "source_dir",
    ["modules/net", "stacks/missing", "../outside", "/etc", "stacks//network", "stacks\\network", "stacks/network/"],
)
def test_gap1_a_folder_that_is_not_a_root_stack_of_the_source_is_refused(ctx: _Ctx, source_dir: str) -> None:
    _with_target(ctx)

    response = ctx.client.post(
        f"/api/v1/projects/{ctx.project['slug']}/stacks", json=_stack_body(source_dir=source_dir)
    )

    assert response.status_code == 400
    assert _refused_field(response) == "source_dir"
    assert _count(ctx.engine, stacks, ctx.project["id"]) == 0


def test_gap1_a_stack_is_refused_when_no_verified_source_is_configured(
    ctx: _Ctx, monkeypatch: pytest.MonkeyPatch
) -> None:
    _with_target(ctx)
    monkeypatch.delenv("SBE_SOURCE_REPO", raising=False)

    response = ctx.client.post(f"/api/v1/projects/{ctx.project['slug']}/stacks", json=_stack_body())

    assert response.status_code == 400
    assert response.json()["detail"] == {"field": "source_dir", "reason": "no verified Terraform source is configured"}


def test_gap1_a_duplicate_stack_folder_for_one_target_is_a_conflict(ctx: _Ctx) -> None:
    _with_target(ctx)
    path = f"/api/v1/projects/{ctx.project['slug']}/stacks"
    assert ctx.client.post(path, json=_stack_body()).status_code == 201

    response = ctx.client.post(path, json=_stack_body())

    assert response.status_code == 409
    assert response.json()["detail"] == "A stack with this source folder already exists for this target."


def test_gap1_an_unknown_target_key_in_the_project_is_refused(ctx: _Ctx) -> None:
    response = ctx.client.post(f"/api/v1/projects/{ctx.project['slug']}/stacks", json=_stack_body(target_key="nope"))

    assert response.status_code == 400
    assert _refused_field(response) == "target_key"


def test_gap1_a_stack_for_another_project_is_not_found(ctx: _Ctx) -> None:
    other = make_project(ctx.engine)

    response = ctx.client.post(f"/api/v1/projects/{other['slug']}/stacks", json=_stack_body())

    assert response.status_code == 404
    assert _count(ctx.engine, stacks, other["id"]) == 0


def test_gap4_a_state_key_is_unique_per_project_over_http(ctx: _Ctx) -> None:
    _with_target(ctx)
    path = f"/api/v1/projects/{ctx.project['slug']}/stacks"
    assert ctx.client.post(path, json=_stack_body(state_key_ref="shared-state")).status_code == 201

    response = ctx.client.post(path, json=_stack_body(source_dir="stacks/app", state_key_ref="shared-state"))

    assert response.status_code == 409
    assert response.json()["detail"] == "A stack with this state key already exists."


@pytest.mark.parametrize(
    "state_key_ref",
    # The secret value is built from parts so that no credential-shaped literal sits in the repository.
    ["arn:fake:s3:::state-bucket", "state-123456789012", "AKIA" + "F" * 16],
)
def test_gap1_a_state_key_that_is_an_arn_an_account_id_or_a_secret_is_refused(ctx: _Ctx, state_key_ref: str) -> None:
    _with_target(ctx)

    response = ctx.client.post(
        f"/api/v1/projects/{ctx.project['slug']}/stacks", json=_stack_body(state_key_ref=state_key_ref)
    )

    assert response.status_code == 400
    assert _refused_field(response) == "state_key_ref"
    assert state_key_ref not in response.text
    assert _count(ctx.engine, stacks, ctx.project["id"]) == 0


# --- GAP-3: role reference at insert ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "role_ref",
    ["arn:fake:iam::FAKE_ACCOUNT:role/sbe-read", "role-123456789012", "Sbe_Read", "sbe read"],
)
def test_gap3_an_arn_an_account_id_or_a_non_name_role_reference_is_refused_at_insert(
    app_engine: Engine, tmp_path: Path, role_ref: str
) -> None:
    project = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    client = _client(tmp_path, app_engine, admin["login"])

    response = client.post(
        f"/api/v1/projects/{project['slug']}/aws-accounts",
        json={"label": "uat-role", "environment": "uat", "account_ref": "acct-ref", "read_role_ref": role_ref},
    )

    assert response.status_code == 400
    assert _refused_field(response) == "read_role_ref"
    assert role_ref not in response.text
    assert _count(app_engine, aws_accounts, project["id"]) == 0


def test_gap3_a_short_role_name_is_accepted(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    client = _client(tmp_path, app_engine, admin["login"])

    response = client.post(
        f"/api/v1/projects/{project['slug']}/aws-accounts",
        json={"label": "uat-ok", "environment": "uat", "account_ref": "acct-ref", "read_role_ref": "sbe-read-uat"},
    )

    assert response.status_code == 201
    assert _count(app_engine, aws_accounts, project["id"]) == 1


# --- D-031: target environment must match the AWS account (T-K-04) -----------------------------------------------


def _audit_count(engine: Engine, project_id: uuid.UUID, action: str) -> int:
    with engine.connect() as conn:
        return int(
            conn.execute(
                select(func.count())
                .select_from(audit_events)
                .where(audit_events.c.project_id == project_id, audit_events.c.action == action)
            ).scalar_one()
        )


def test_t_k_04_a_target_environment_that_does_not_match_its_account_is_refused(ctx: _Ctx) -> None:
    response = ctx.client.post(
        f"/api/v1/projects/{ctx.project['slug']}/targets",
        json=_target_body(environment="production"),
    )

    assert response.status_code == 400
    assert _refused_field(response) == "environment"
    assert _count(ctx.engine, targets, ctx.project["id"]) == 0
    assert _audit_count(ctx.engine, ctx.project["id"], "target.create") == 0


# --- D-031: read-only stack list for project members (T-K-05) -----------------------------------------------------


def test_t_k_05_a_project_member_can_list_stacks_of_that_project(ctx: _Ctx) -> None:
    _with_target(ctx)
    created = ctx.client.post(
        f"/api/v1/projects/{ctx.project['slug']}/stacks",
        json=_stack_body(state_key_ref="state-network"),
    )
    assert created.status_code == 201, created.text

    response = ctx.client.get(f"/api/v1/projects/{ctx.project['slug']}/stacks")

    assert response.status_code == 200, response.text
    assert response.json() == [
        {
            "target_key": "uat-east",
            "source_dir": "stacks/network",
            "state_key_ref": "state-network",
            "status": "active",
            "depends_on": None,
        }
    ]


def test_t_k_05_listing_stacks_of_another_project_is_not_found(ctx: _Ctx) -> None:
    other = make_project(ctx.engine)

    response = ctx.client.get(f"/api/v1/projects/{other['slug']}/stacks")

    assert response.status_code == 404
    assert response.json()["detail"] == "not found"


def test_t_k_05_a_viewer_member_can_list_stacks(
    app_engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    viewer = make_user(app_engine, project, "viewer")
    _account(app_engine, project["id"])
    monkeypatch.setenv("SBE_SOURCE_REPO", str(_source(tmp_path)))
    admin_client = _client(tmp_path, app_engine, admin["login"])
    assert admin_client.post(f"/api/v1/projects/{project['slug']}/targets", json=_target_body()).status_code == 201
    assert admin_client.post(f"/api/v1/projects/{project['slug']}/stacks", json=_stack_body()).status_code == 201

    response = _client(tmp_path, app_engine, viewer["login"]).get(f"/api/v1/projects/{project['slug']}/stacks")

    assert response.status_code == 200, response.text
    assert response.json()[0]["source_dir"] == "stacks/network"


def test_t_k_05_listing_stacks_of_an_unknown_project_is_not_found(ctx: _Ctx) -> None:
    response = ctx.client.get("/api/v1/projects/no-such-project/stacks")

    assert response.status_code == 404
    assert response.json()["detail"] == "not found"


def test_t_k_06_a_duplicate_state_key_is_allowed_in_another_project(ctx: _Ctx, tmp_path: Path) -> None:
    _with_target(ctx)
    path = f"/api/v1/projects/{ctx.project['slug']}/stacks"
    assert ctx.client.post(path, json=_stack_body(state_key_ref="shared-state")).status_code == 201

    other = make_project(ctx.engine)
    other_admin = make_user(ctx.engine, other, "admin")
    _account(ctx.engine, other["id"])
    other_client = _client(tmp_path, ctx.engine, other_admin["login"])
    assert other_client.post(f"/api/v1/projects/{other['slug']}/targets", json=_target_body()).status_code == 201

    response = other_client.post(
        f"/api/v1/projects/{other['slug']}/stacks",
        json=_stack_body(state_key_ref="shared-state"),
    )

    assert response.status_code == 201, response.text
    assert _count(ctx.engine, stacks, other["id"]) == 1

