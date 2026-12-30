"""Stage F end to end on real PostgreSQL 16 as sbe_app (T-F05): CodeReady, validated, one local commit, CodeCommitted.

The validator is a SIMULATED worker; git and PostgreSQL are real. The repository is a disposable local fixture.
"""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, insert, select, update

from app.db.schema import (
    audit_events,
    code_revisions,
    local_commits,
    platform_events,
    request_events,
    requests,
    validation_results,
)
from app.services import lifecycle_store
from app.services.lifecycle_store import PROMOTION_DIR, ValidationPipeline
from app.services.local_promotion import Promotion, PromotionError
from app.services.validation import ValidationInput, ValidationOutcome, git
from tests.db.stage_b_support import make_project, make_target, make_user
from tests.validation_support import PASS, STACK, commit, head, log, make_source, note, request_for, simulated_worker


def code_ready(app: Engine, owner: Engine, source: Path, change: Any = None) -> tuple[ValidationInput, uuid.UUID]:
    project = make_project(app)
    user = make_user(owner, project, "requester")
    target = make_target(app, project)
    request = request_for(source, change or note(), f"req-{uuid.uuid4().hex[:8]}")
    with app.begin() as conn:
        row_id = conn.execute(
            insert(requests)
            .values(
                code=request.request_id,
                project_id=project["id"],
                target_id=target["id"],
                origin="dashboard",
                created_by_user_id=user["id"],
                execution_mode="manual_ide",
                operation="create",
                resource_type="aws_subnet",
                summary="test",
                state="CodeReady",
                idempotency_key=uuid.uuid4().hex,
                input_hash=uuid.uuid4().hex * 2,
            )
            .returning(requests.c.id)
        ).scalar_one()
        conn.execute(
            insert(code_revisions).values(
                project_id=project["id"],
                request_id=row_id,
                sequence=1,
                diff_path="test.diff",
                diff_sha256=request.diff_sha256,
            )
        )
    return request, row_id


def read(app: Engine, row_id: uuid.UUID) -> tuple[str, int, list[Any], list[Any]]:
    with app.connect() as conn:
        state, version = conn.execute(
            select(requests.c.state, requests.c.state_version).where(requests.c.id == row_id)
        ).one()
        results = conn.execute(select(validation_results).where(validation_results.c.request_id == row_id)).fetchall()
        commits = conn.execute(select(local_commits).where(local_commits.c.request_id == row_id)).fetchall()
    return state, version, list(results), list(commits)


def test_code_ready_to_code_committed_with_exactly_one_commit(
    app_engine: Engine, owner_engine: Engine, tmp_path: Path
) -> None:
    source = make_source(tmp_path)
    request, row_id = code_ready(app_engine, owner_engine, source)
    pipeline = ValidationPipeline(app_engine, tmp_path / "work", max_attempts=3, wait_seconds=30)

    with simulated_worker(tmp_path / "work", {"base": PASS, "candidate": PASS}) as jobs:
        first = pipeline(request)
        again = pipeline(request)

    assert isinstance(first, Promotion) and isinstance(again, Promotion)
    assert (again.commit_sha, again.reused, len(jobs)) == (first.commit_sha, True, 1)
    state, version, results, commits = read(app_engine, row_id)
    assert (state, version) == ("CodeCommitted", 2)
    with app_engine.connect() as conn:
        hops = conn.execute(
            select(request_events.c.to_state).where(request_events.c.request_id == row_id).order_by(request_events.c.id)
        ).scalars().all()
    assert hops == ["Validated", "CodeCommitted"]
    assert [(r.status, r.base_sha, r.mode) for r in results] == [("passed", request.base_sha, "simulated")]
    assert [(c.branch, c.commit_sha) for c in commits] == [(f"req/{request.request_id}", first.commit_sha)]
    (repo,) = (tmp_path / "work" / PROMOTION_DIR).iterdir()
    refs = git(["for-each-ref", "--format=%(refname)"], cwd=repo).decode().split()
    assert refs == ["refs/heads/main", f"refs/heads/req/{request.request_id}"]
    assert int(git(["rev-list", "--all", "--count"], cwd=repo)) == 2 and git(["remote"], cwd=repo) == b""
    with app_engine.connect() as conn:
        events = (
            conn.execute(select(platform_events.c.event_type).where(platform_events.c.request_id == row_id))
            .scalars()
            .all()
        )
        actions = conn.execute(select(audit_events.c.action).where(audit_events.c.request_id == row_id)).scalars().all()
    assert events == ["request.progress", "request.progress"]
    assert sorted(actions) == ["request.commit", "request.validate"]


@pytest.mark.parametrize(
    ("candidate", "change", "status", "state"),
    [
        ((1, log(fmt=1), {}), None, "failed", "NeedsCorrection"),
        ((3, "", {}), None, "unavailable", "CodeReady"),
        (PASS, "outside", "failed", "NeedsCorrection"),
    ],
    ids=["check-failed", "tool-missing", "pre-init"],
)
def test_no_commit_without_a_pass(
    app_engine: Engine,
    owner_engine: Engine,
    tmp_path: Path,
    candidate: tuple[int, str, dict[str, object]],
    change: str | None,
    status: str,
    state: str,
) -> None:
    outside = (lambda clone: (clone / STACK / "x.sh").write_bytes(b"x\n")) if change else None
    request, row_id = code_ready(app_engine, owner_engine, make_source(tmp_path), outside)

    with simulated_worker(tmp_path / "work", {"base": PASS, "candidate": candidate}):
        ValidationPipeline(app_engine, tmp_path / "work", max_attempts=3, wait_seconds=30)(request)

    found_state, _, results, commits = read(app_engine, row_id)
    assert (found_state, [r.status for r in results], commits) == (state, [status], [])
    assert not (tmp_path / "work" / PROMOTION_DIR).exists()


def test_non_overlapping_base_move_between_validation_and_commit_reapplies(
    app_engine: Engine, owner_engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = make_source(tmp_path)
    request, row_id = code_ready(app_engine, owner_engine, source)
    real = lifecycle_store.ensure_fixture_repo

    def moved_first(*args: Any) -> Path:
        commit(source, "someone else")  # empty commit: the validated patch still applies
        return real(*args)

    monkeypatch.setattr(lifecycle_store, "ensure_fixture_repo", moved_first)
    with simulated_worker(tmp_path / "work", {"base": PASS, "candidate": PASS}):
        result = ValidationPipeline(app_engine, tmp_path / "work", max_attempts=3, wait_seconds=30)(request)

    assert isinstance(result, Promotion) and result.reused is False
    state, _, results, commits = read(app_engine, row_id)
    moved = head(source)
    assert (state, [r.status for r in results]) == ("CodeCommitted", ["passed"])
    assert [(c.branch, c.commit_sha) for c in commits] == [(f"req/{request.request_id}", result.commit_sha)]
    (repo,) = (tmp_path / "work" / PROMOTION_DIR).iterdir()
    parent = git(["rev-parse", f"{result.commit_sha}^"], cwd=repo).decode().strip()
    refs = git(["for-each-ref", "--format=%(refname) %(objectname)"], cwd=repo).decode().splitlines()
    assert parent == moved
    assert dict(line.split(" ", 1) for line in refs) == {
        "refs/heads/main": moved,
        f"refs/heads/req/{request.request_id}": result.commit_sha,
    }
    assert git(["remote"], cwd=repo) == b""


def test_overlapping_base_move_between_validation_and_commit_stays_validated(
    app_engine: Engine, owner_engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = make_source(tmp_path)
    request, row_id = code_ready(app_engine, owner_engine, source)
    real = lifecycle_store.ensure_fixture_repo

    def moved_first(*args: Any) -> Path:
        (source / STACK / "request.tf").write_bytes(b"# someone else\n")
        commit(source, "overlapping")
        return real(*args)

    monkeypatch.setattr(lifecycle_store, "ensure_fixture_repo", moved_first)
    with simulated_worker(tmp_path / "work", {"base": PASS, "candidate": PASS}):
        with pytest.raises(PromotionError, match="patch_does_not_apply"):
            ValidationPipeline(app_engine, tmp_path / "work", max_attempts=3, wait_seconds=30)(request)

    state, _, results, commits = read(app_engine, row_id)
    assert (state, [r.status for r in results], commits) == ("Validated", ["passed"], [])
    promotion = tmp_path / "work" / PROMOTION_DIR
    if promotion.exists():
        for repo in promotion.iterdir():
            refs = git(["for-each-ref", "--format=%(refname)"], cwd=repo).decode().split()
            assert f"refs/heads/req/{request.request_id}" not in refs


def test_temporary_refusal_stays_validated_and_resumes_without_a_second_run(
    app_engine: Engine, owner_engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    request, row_id = code_ready(app_engine, owner_engine, make_source(tmp_path))
    pipeline = ValidationPipeline(app_engine, tmp_path / "work", max_attempts=3, wait_seconds=30)

    def unavailable(*args: Any) -> Path:
        raise PromotionError("fixture_repository_unavailable")

    with simulated_worker(tmp_path / "work", {"base": PASS, "candidate": PASS}) as jobs:
        with monkeypatch.context() as patched:
            patched.setattr(lifecycle_store, "ensure_fixture_repo", unavailable)
            with pytest.raises(PromotionError):
                pipeline(request)
        held = read(app_engine, row_id)
        result = pipeline(request)

    assert (held[0], held[3], len(jobs)) == ("Validated", [], 1)
    assert isinstance(result, Promotion)
    assert read(app_engine, row_id)[0] == "CodeCommitted"


@pytest.mark.parametrize("became", ["state", "revision"])
def test_stale_result_makes_no_branch_and_records_nothing(
    app_engine: Engine, owner_engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, became: str
) -> None:
    request, row_id = code_ready(app_engine, owner_engine, make_source(tmp_path))
    pipeline = ValidationPipeline(app_engine, tmp_path / "work", max_attempts=3, wait_seconds=30)
    real = pipeline._service._run

    def overtaken(*args: Any) -> Any:
        verdict = real(*args)
        with app_engine.begin() as conn:
            if became == "state":
                conn.execute(update(requests).where(requests.c.id == row_id).values(state="NeedsCorrection"))
            else:
                project_id = conn.execute(select(requests.c.project_id).where(requests.c.id == row_id)).scalar_one()
                conn.execute(
                    insert(code_revisions).values(
                        project_id=project_id,
                        request_id=row_id,
                        sequence=2,
                        diff_path="newer.diff",
                        diff_sha256="0" * 64,
                    )
                )
        return verdict

    monkeypatch.setattr(pipeline._service, "_run", overtaken)
    with simulated_worker(tmp_path / "work", {"base": PASS, "candidate": PASS}):
        outcome = pipeline(request)

    assert isinstance(outcome, ValidationOutcome) and outcome.recorded is False
    _, _, results, commits = read(app_engine, row_id)
    assert (results, commits) == ([], [])
    assert not (tmp_path / "work" / PROMOTION_DIR).exists()
