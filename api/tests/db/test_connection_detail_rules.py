"""D.1 connection detail rules over HTTP on real PostgreSQL 16 (phase 02d, D.1 gaps D1-1 and D1-2).

The same rules that the discovery unit validator applies are enforced by the connection routes. A refused value is
never written, and the error names the field, never the rejected value.
"""

from __future__ import annotations

import uuid
from pathlib import Path

import pytest
from sqlalchemy import Engine, Table, func, select

from app.db.schema import aws_accounts, repository_connections
from tests.db.stage_b_support import make_project, make_user
from tests.db.test_stage_c_api import _client


def _count(engine: Engine, table: Table, project_id: uuid.UUID) -> int:
    with engine.begin() as conn:
        return int(
            conn.execute(select(func.count()).select_from(table).where(table.c.project_id == project_id)).scalar_one()
        )


@pytest.mark.parametrize(
    ("field", "body"),
    [
        ("account_ref", {"label": "uat-a", "environment": "uat", "account_ref": "acct-123456789012"}),
        (
            "read_role_ref",
            {"label": "uat-b", "environment": "uat", "account_ref": "acct-x", "read_role_ref": "role-123456789012"},
        ),
        ("label", {"label": "uat-123456789012", "environment": "uat", "account_ref": "acct-y"}),
    ],
)
def test_D1_1_a_12_digit_account_id_inside_a_value_is_refused_in_any_aws_field(
    app_engine: Engine, tmp_path: Path, field: str, body: dict[str, str]
) -> None:
    project = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    client = _client(tmp_path, app_engine, admin["login"])
    path = f"/api/v1/projects/{project['slug']}/aws-accounts"

    response = client.post(path, json=body)

    assert response.status_code == 400
    assert response.json()["detail"]["field"] == field
    assert "123456789012" not in response.text
    assert _count(app_engine, aws_accounts, project["id"]) == 0


def test_D1_1_clean_references_are_still_accepted(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    client = _client(tmp_path, app_engine, admin["login"])

    response = client.post(
        f"/api/v1/projects/{project['slug']}/aws-accounts",
        json={"label": "uat-ok", "environment": "uat", "account_ref": "acct-ref-ok", "read_role_ref": "sbe-read"},
    )

    assert response.status_code == 201
    assert _count(app_engine, aws_accounts, project["id"]) == 1


@pytest.mark.parametrize(
    ("field", "repo_ref", "default_branch"),
    [
        ("repo_ref", "acme/123456789012", "main"),
        ("default_branch", "acme/infra", "a..b"),
        ("default_branch", "acme/infra", "-main"),
        ("default_branch", "acme/infra", "main/"),
        ("default_branch", "acme/infra", "main."),
        ("default_branch", "acme/infra", "release-123456789012"),
    ],
)
def test_D1_2_repository_reference_and_default_branch_use_the_d1_rules(
    app_engine: Engine, tmp_path: Path, field: str, repo_ref: str, default_branch: str
) -> None:
    project = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    client = _client(tmp_path, app_engine, admin["login"])

    response = client.post(
        f"/api/v1/projects/{project['slug']}/repositories",
        json={"label": "terraform-src", "repo_ref": repo_ref, "default_branch": default_branch},
    )

    assert response.status_code == 400
    assert response.json()["detail"]["field"] == field
    assert _count(app_engine, repository_connections, project["id"]) == 0


def test_D1_2_a_plain_default_branch_is_accepted(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    client = _client(tmp_path, app_engine, admin["login"])
    path = f"/api/v1/projects/{project['slug']}/repositories"

    default = client.post(path, json={"label": "src-default", "repo_ref": "acme/infra"})
    release = client.post(
        path, json={"label": "src-release", "repo_ref": "acme/infra", "default_branch": "release/1.0"}
    )

    assert default.status_code == 201
    assert release.status_code == 201
    assert _count(app_engine, repository_connections, project["id"]) == 2
