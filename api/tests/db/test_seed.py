"""Demo seed (B.1): runs only in local mode, twice without duplicates, on real PostgreSQL 16."""

from __future__ import annotations

import os

import pytest
from sqlalchemy import Engine, text

from app.seed import main


def _counts(engine: Engine) -> tuple[int, int, int]:
    with engine.connect() as conn:
        projects = conn.execute(
            text("SELECT count(*) FROM projects WHERE slug IN ('proj-demo', 'proj-other')")
        ).scalar_one()
        targets = conn.execute(
            text(
                "SELECT count(*) FROM targets t JOIN projects p ON p.id = t.project_id "
                "WHERE p.slug IN ('proj-demo', 'proj-other') "
                "AND t.key IN ('unified-uat', 'client-staging', 'other-uat')"
            )
        ).scalar_one()
        members = conn.execute(
            text(
                "SELECT count(*) FROM project_memberships m JOIN projects p ON p.id = m.project_id "
                "WHERE p.slug = 'proj-demo' AND m.role = 'admin'"
            )
        ).scalar_one()
    return projects, targets, members


def test_seed_is_idempotent_and_local_only(owner_engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL_MIGRATE", os.environ["TEST_OWNER_DATABASE_URL"])

    # Refused outside the local setup: nothing is written.
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SBE_SEED_DEMO", "1")
    assert main() == 0
    assert _counts(owner_engine)[0] == 0

    monkeypatch.setenv("APP_ENV", "local")
    assert main() == 0
    first = _counts(owner_engine)
    assert first == (2, 3, 1)

    # Running again changes nothing.
    assert main() == 0
    assert _counts(owner_engine) == first


def test_seed_demo_requests_are_pending_with_queued_jobs(owner_engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL_MIGRATE", os.environ["TEST_OWNER_DATABASE_URL"])
    monkeypatch.setenv("APP_ENV", "local")
    monkeypatch.setenv("SBE_SEED_DEMO", "1")
    assert main() == 0
    assert main() == 0  # a second run must not add requests or jobs

    query = text(
        "SELECT r.code, r.state, p.slug, t.key, (SELECT count(*) FROM jobs j WHERE j.request_id = r.id) "
        "FROM requests r JOIN projects p ON p.id = r.project_id JOIN targets t ON t.id = r.target_id "
        "WHERE r.code IN ('req-0101', 'req-0202', 'req-0303') ORDER BY r.code"
    )
    with owner_engine.connect() as conn:
        rows = [tuple(row) for row in conn.execute(query).all()]
    assert rows == [
        ("req-0101", "Pending", "proj-demo", "unified-uat", 1),
        ("req-0202", "Pending", "proj-other", "other-uat", 1),
        ("req-0303", "Pending", "proj-demo", "unified-uat", 1),
    ]
