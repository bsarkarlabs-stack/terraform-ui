"""F06 validation report endpoint on real PostgreSQL 16 as sbe_app. The validator is a SIMULATED worker."""

from __future__ import annotations

import uuid
from datetime import timedelta
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import Engine, insert, select, update

from app.config import AppSettings
from app.db.schema import code_revisions, projects, requests
from app.main import create_app
from app.routers import validation_api
from app.services.lifecycle_store import ValidationPipeline
from app.settings import McpSettings
from tests.db.stage_b_support import make_project, make_target, make_user
from tests.db.test_validation_pipeline_db import code_ready
from tests.validation_support import PASS, log, make_source, request_for, simulated_worker, write


def _client(tmp_path: Path, engine: Engine, login: str) -> TestClient:
    settings = AppSettings(
        app_env="local",
        database_url=None,
        auth_mode="local_test",
        dev_user_login=login,
        heartbeat_timeout=timedelta(seconds=120),
        sweep_interval=timedelta(seconds=15),
    )
    mcp = McpSettings(
        token=None,
        projects=frozenset(),
        work_dir=tmp_path,
        source_repo=None,
        lease_ttl=timedelta(minutes=15),
        seed_demo=False,
    )
    app = create_app(mcp, app_settings=settings, engine=engine)
    app.include_router(validation_api.router)  # harmless when main.py registers it too
    return TestClient(app)


def _slug(app: Engine, row_id: uuid.UUID) -> tuple[str, dict[str, Any]]:
    with app.connect() as conn:
        row = conn.execute(
            select(projects.c.id, projects.c.slug)
            .join(requests, requests.c.project_id == projects.c.id)
            .where(requests.c.id == row_id)
        ).one()
    return row.slug, {"id": row.id, "slug": row.slug}


def test_report_shows_failed_run_corrected_resubmission_and_local_commit(
    app_engine: Engine, owner_engine: Engine, tmp_path: Path
) -> None:
    source = make_source(tmp_path)
    request, row_id = code_ready(app_engine, owner_engine, source)
    slug, project = _slug(app_engine, row_id)
    viewer = make_user(app_engine, project, "viewer")
    work = tmp_path / "work"
    pipeline = ValidationPipeline(app_engine, work, max_attempts=3, wait_seconds=30)
    url = f"/api/v1/projects/{slug}/requests/{request.request_id}/validation"

    with _client(work, app_engine, viewer["login"]) as client:
        before = client.get(url).json()
        assert (before["latest_revision"], before["runs"], before["commit"]) == (1, [], None)

        with simulated_worker(work, {"base": PASS, "candidate": (1, log(fmt=1), {})}):
            pipeline(request)
        failed = client.get(url).json()

        # The corrected resubmission: a new revision, back to CodeReady.
        fixed = request_for(source, write("stacks/net/request.tf", b"# corrected\n"), request.request_id)
        with app_engine.begin() as conn:
            conn.execute(update(requests).where(requests.c.id == row_id).values(state="CodeReady"))
            conn.execute(
                insert(code_revisions).values(
                    project_id=project["id"],
                    request_id=row_id,
                    sequence=2,
                    diff_path="test2.diff",
                    diff_sha256=fixed.diff_sha256,
                )
            )
        with simulated_worker(work, {"base": PASS, "candidate": PASS}):
            pipeline(fixed)
        passed = client.get(url).json()

    assert (failed["failed_attempts"], failed["commit"]) == (1, None)
    assert (failed["feedback"]["next_action"], failed["feedback"]["retries_remaining"]) == ("correct_and_resubmit", 2)
    assert (passed["feedback"]["status"], passed["feedback"]["next_action"]) == ("passed", "none")
    assert {r["mode"] for r in passed["runs"]} == {"simulated"}
    (run,) = failed["runs"]
    assert (run["status"], run["findings_total"]) == ("failed", 1)
    assert run["findings"][0]["finding_code"] == "terraform_fmt"
    assert {p["id"]: p["state"] for p in run["phases"]}["fmt"] == "failed"

    assert [(r["revision"], r["status"]) for r in passed["runs"]] == [(2, "passed"), (1, "failed")]
    assert passed["latest_revision"] == 2
    assert passed["commit"]["branch"] == f"req/{request.request_id}"
    assert passed["commit"]["base_sha"] == fixed.base_sha
    assert "patch" not in str(passed) and "diff_path" not in str(passed)


def test_hidden_requests_are_404(app_engine: Engine, owner_engine: Engine, tmp_path: Path) -> None:
    source = make_source(tmp_path)
    request, row_id = code_ready(app_engine, owner_engine, source)
    slug, project = _slug(app_engine, row_id)
    other = make_project(app_engine)
    outsider = make_user(app_engine, other, "viewer")
    member = make_user(app_engine, project, "viewer")
    # A target only someone else may use, holding the request: hidden from the plain member.
    allowed = make_user(app_engine, project, "requester")
    hidden = make_target(app_engine, project, restricted_to=[(allowed, "requester")])
    code = request.request_id

    with _client(tmp_path, app_engine, outsider["login"]) as client:
        assert client.get(f"/api/v1/projects/{slug}/requests/{code}/validation").status_code == 404
        # The same code under the caller's own project.
        assert client.get(f"/api/v1/projects/{other['slug']}/requests/{code}/validation").status_code == 404
    with _client(tmp_path, app_engine, member["login"]) as client:
        url = f"/api/v1/projects/{slug}/requests/{code}/validation"
        assert client.get(url).status_code == 200
        with owner_engine.begin() as conn:
            conn.execute(update(requests).where(requests.c.id == row_id).values(target_id=hidden["id"]))
        assert client.get(url).status_code == 404


def test_phase_states_never_claim_a_pass_without_one() -> None:
    def states(status: str, *rules: str) -> str:
        return " ".join(p["state"][0] for p in validation_api.phases_of(status, rules))

    # pre_init fmt tflint trivy init validate
    assert states("passed") == "p p p p p p"
    assert states("unavailable", "validator-unavailable") == "u u u u u u"
    assert states("failed", "path-outside-stack") == "f s s s s s"
    assert states("failed", "validation-retry-limit") == "s s s s s s"
    assert states("failed", "terraform-init") == "p p p p f s"
    assert states("failed", "terraform-validate", "AVD-AWS-0104") == "p p p f p f"
    assert states("failed", "terraform_unused_declarations") == "p p f p p p"
