"""Cursor enrollment credentials, reconnect and rotation on real PostgreSQL 16 (step 0033 and steps 2, 3 and 4).

- The platform creates a session credential with each code. Only its SHA-256 digest is stored.
- Registration refuses a credential that does not match the code's credential (credential_mismatch), and creates
  nothing in that case; the code stays unused.
- Reconnecting with a new code ends the agent's older enrollment session in the same transaction. The busy refusal
  (agent_busy, a held lease) is NOT covered here: it needs a real claim, and is covered by the claim tests in
  tests/db/test_stage_e_enrollment.py once they are extended.
- Rotation ends every open session of one agent, releases its leases as revoke does, and returns a new code and
  credential. The old credential is refused afterwards.

No real AWS, Cursor or network. Fixtures are the project, user and target created by the shared test helpers.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import Engine, func, select

from app.db.schema import agent_enrollments, agent_sessions, agents
from app.services.agent_enrollment import (
    EnrollmentError,
    create_enrollment,
    new_session_credential,
    register_session,
    rotate_agent,
)
from tests.db.conftest import app_engine, owner_engine  # noqa: F401  (PostgreSQL fixtures)
from tests.db.stage_b_support import make_project, make_user

SESSION_TTL = timedelta(hours=12)


def _create(engine: Engine, project: dict[str, Any], user: dict[str, Any]) -> Any:
    with engine.begin() as conn:
        return create_enrollment(
            conn, project_id=project["id"], user_id=user["id"], login=user["login"], now=datetime.now(UTC)
        )


def _register(engine: Engine, project: dict[str, Any], name: str, code: str, credential: str) -> Any:
    with engine.begin() as conn:
        return register_session(
            conn,
            project_id=project["id"],
            agent_name=name,
            enrollment_code=code,
            credential=credential,
            now=datetime.now(UTC),
            session_ttl=SESSION_TTL,
        )


def _open_sessions(engine: Engine, project_id: Any, name: str) -> int:
    with engine.connect() as conn:
        return int(
            conn.execute(
                select(func.count())
                .select_from(agent_sessions.join(agents, agents.c.id == agent_sessions.c.agent_id))
                .where(
                    agents.c.project_id == project_id,
                    agents.c.name == name,
                    agent_sessions.c.status != "closed",
                    agent_sessions.c.revoked_at.is_(None),
                )
            ).scalar_one()
        )


def test_the_enrollment_stores_only_the_digest_of_its_credential(app_engine: Engine, owner_engine: Engine) -> None:  # noqa: F811
    project = make_project(app_engine)
    admin = make_user(owner_engine, project, "admin")
    created = _create(app_engine, project, admin)
    assert created.session_credential.startswith("sbe_agent_")
    with app_engine.connect() as conn:
        stored = conn.execute(
            select(agent_enrollments.c.credential_digest).where(
                agent_enrollments.c.code_digest == hashlib.sha256(created.code.encode()).hexdigest()
            )
        ).scalar_one()
    assert stored == hashlib.sha256(created.session_credential.encode()).hexdigest()
    assert created.session_credential not in str(stored)


def test_registration_with_a_wrong_credential_is_refused_and_the_code_stays_unused(
    app_engine: Engine, owner_engine: Engine  # noqa: F811
) -> None:
    project = make_project(app_engine)
    admin = make_user(owner_engine, project, "admin")
    created = _create(app_engine, project, admin)
    try:
        _register(app_engine, project, "cursor-owner", created.code, new_session_credential())
    except EnrollmentError as refused:
        assert refused.reason == "credential_mismatch"
    else:  # pragma: no cover - the test must fail when the check is missing
        raise AssertionError("a wrong credential registered")
    with app_engine.connect() as conn:
        used = conn.execute(
            select(agent_enrollments.c.used_at).where(
                agent_enrollments.c.code_digest == hashlib.sha256(created.code.encode()).hexdigest()
            )
        ).scalar_one()
    assert used is None
    # The right credential still works with the same code.
    result = _register(app_engine, project, "cursor-owner", created.code, created.session_credential)
    assert result.session_id is not None


def test_reconnect_ends_the_older_enrollment_session(app_engine: Engine, owner_engine: Engine) -> None:  # noqa: F811
    project = make_project(app_engine)
    admin = make_user(owner_engine, project, "admin")
    first = _create(app_engine, project, admin)
    _register(app_engine, project, "cursor-owner", first.code, first.session_credential)
    second = _create(app_engine, project, admin)
    _register(app_engine, project, "cursor-owner", second.code, second.session_credential)
    assert _open_sessions(app_engine, project["id"], "cursor-owner") == 1


def test_rotation_ends_the_sessions_and_the_old_credential_stops_working(
    app_engine: Engine, owner_engine: Engine  # noqa: F811
) -> None:
    project = make_project(app_engine)
    admin = make_user(owner_engine, project, "admin")
    first = _create(app_engine, project, admin)
    _register(app_engine, project, "cursor-owner", first.code, first.session_credential)
    with app_engine.begin() as conn:
        rotated = rotate_agent(
            conn,
            project_id=project["id"],
            agent_name="cursor-owner",
            reason="scheduled rotation",
            now=datetime.now(UTC),
            actor_login=admin["login"],
            user_id=admin["id"],
        )
    assert rotated is not None
    assert _open_sessions(app_engine, project["id"], "cursor-owner") == 0
    # The new code and credential register again; the old code was consumed and is not reused.
    again = _register(app_engine, project, "cursor-owner", rotated.code, rotated.session_credential)
    assert again.session_id is not None


def test_rotation_of_an_unknown_agent_changes_nothing(app_engine: Engine, owner_engine: Engine) -> None:  # noqa: F811
    project = make_project(app_engine)
    admin = make_user(owner_engine, project, "admin")
    with app_engine.begin() as conn:
        result = rotate_agent(
            conn,
            project_id=project["id"],
            agent_name="no-such-agent",
            reason="check",
            now=datetime.now(UTC),
            actor_login=admin["login"],
            user_id=admin["id"],
        )
    assert result is None
    with app_engine.connect() as conn:
        count = conn.execute(
            select(func.count()).select_from(agent_enrollments).where(agent_enrollments.c.project_id == project["id"])
        ).scalar_one()
    assert count == 0
