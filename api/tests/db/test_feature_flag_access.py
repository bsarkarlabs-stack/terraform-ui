"""A feature flag never replaces sign-in or role checks (D-035). Real memberships on PostgreSQL 16."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.auth.rbac import require_project
from app.config import AppSettings
from app.feature_flags import require_feature
from app.main import create_app
from tests.db.test_requests_api import _mcp, _project

FLAG = "project_activation"


def _status(
    tmp_path: Path, engine: Engine, *, slug: str, login: str, flag_on: bool, auth_mode: str = "local_test"
) -> int:
    settings = AppSettings(
        app_env="local",
        database_url=None,
        auth_mode=auth_mode,
        dev_user_login=login,
        heartbeat_timeout=timedelta(seconds=120),
        sweep_interval=timedelta(seconds=15),
        features=frozenset({FLAG}) if flag_on else frozenset(),
    )
    app = create_app(_mcp(tmp_path), app_settings=settings, engine=engine)

    @app.post(
        "/api/v1/projects/{slug}/flag-probe",
        dependencies=[Depends(require_feature(FLAG)), Depends(require_project("manage_project"))],
    )
    def probe() -> dict[str, bool]:
        return {"reached": True}

    with TestClient(app) as client:
        return client.post(f"/api/v1/projects/{slug}/flag-probe").status_code


@pytest.mark.parametrize(
    ("role", "expected"), [("admin", 200), ("requester", 403), ("viewer", 403), ("auditor", 403), (None, 404)]
)
def test_with_the_flag_on_the_role_still_decides(
    tmp_path: Path, app_engine: Engine, role: str | None, expected: int
) -> None:
    project = _project(app_engine, role)
    assert _status(tmp_path, app_engine, slug=project["slug"], login=project["login"], flag_on=True) == expected


def test_with_the_flag_on_sign_in_is_still_needed(tmp_path: Path, app_engine: Engine) -> None:
    project = _project(app_engine, "admin")
    status = _status(tmp_path, app_engine, slug=project["slug"], login=project["login"], flag_on=True, auth_mode="none")
    assert status == 401


def test_with_the_flag_on_an_admin_of_another_project_is_refused(tmp_path: Path, app_engine: Engine) -> None:
    project, other = _project(app_engine, "admin"), _project(app_engine, "admin")
    assert _status(tmp_path, app_engine, slug=project["slug"], login=other["login"], flag_on=True) == 404


def test_with_the_flag_off_even_an_admin_gets_404(tmp_path: Path, app_engine: Engine) -> None:
    project = _project(app_engine, "admin")
    assert _status(tmp_path, app_engine, slug=project["slug"], login=project["login"], flag_on=False) == 404
