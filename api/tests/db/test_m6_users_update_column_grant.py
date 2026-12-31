"""M6 (security): the runtime role sbe_app must not be able to set users.platform_admin.

Background: migration 0002 grants `UPDATE` on the whole `users` table to sbe_app. That lets the app role set
platform_admin = true, although api/app/db/schema.py says the flag is not assignable through any API route. The fix
(owned by developer-05) is a column-level grant in migration 0007: revoke the table-wide UPDATE and grant UPDATE on
the columns the app really writes. Until that lands, test 1 fails on main. That failure is the proof of the bug.

Real PostgreSQL 16 only (tests/db conftest). Each write that must fail runs in a savepoint and is rolled back, so no
test leaves a platform admin behind. Each test uses a fresh user (tests/db/stage_b_support).
"""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import Any

import pytest
from sqlalchemy import Connection, Engine, select, update
from sqlalchemy.exc import DBAPIError

from app.db.schema import users
from tests.db.helpers import sqlstate
from tests.db.stage_b_support import make_user

PRIVILEGE = "42501"  # insufficient_privilege

pytestmark = pytest.mark.skipif(not os.environ.get("TEST_APP_DATABASE_URL"), reason="needs PostgreSQL (owner run)")


def _expect_privilege_error(engine: Engine, action: Callable[[Connection], Any]) -> None:
    """Run one write that must be refused with insufficient_privilege. The write is rolled back in every case."""
    with engine.connect() as conn:
        outer = conn.begin()
        try:
            with pytest.raises(DBAPIError) as info:
                with conn.begin_nested():
                    action(conn)
            assert sqlstate(info.value) == PRIVILEGE, f"expected {PRIVILEGE}, got {sqlstate(info.value)}: {info.value}"
        finally:
            outer.rollback()


def test_m6_1_runtime_role_cannot_set_platform_admin(app_engine: Engine) -> None:
    user = make_user(app_engine)
    user_id = user["id"]
    _expect_privilege_error(
        app_engine,
        lambda c: c.execute(update(users).where(users.c.id == user_id).values(platform_admin=True)),
    )
    with app_engine.connect() as conn:
        is_admin = conn.execute(select(users.c.platform_admin).where(users.c.id == user_id)).scalar_one()
    assert is_admin is False


def test_m6_2_runtime_role_can_update_display_name(app_engine: Engine) -> None:
    user = make_user(app_engine)
    user_id = user["id"]
    with app_engine.begin() as conn:
        conn.execute(update(users).where(users.c.id == user_id).values(display_name="M6 renamed"))
    with app_engine.connect() as conn:
        name = conn.execute(select(users.c.display_name).where(users.c.id == user_id)).scalar_one()
    assert name == "M6 renamed"


def test_m6_3_runtime_role_can_update_status(app_engine: Engine) -> None:
    # Migration 0007 grants UPDATE (display_name, status) to sbe_app on purpose, so this is a grant check on the
    # migration contract. It does not need an app code path; the app need not call it for the grant to be tested.
    user = make_user(app_engine)
    user_id = user["id"]
    with app_engine.begin() as conn:
        conn.execute(update(users).where(users.c.id == user_id).values(status="disabled"))
    with app_engine.connect() as conn:
        status = conn.execute(select(users.c.status).where(users.c.id == user_id)).scalar_one()
    assert status == "disabled"


@pytest.mark.skip(
    reason="no runtime user-update function exists in api/app: the only UPDATE of users is app/seed.py "
    "(platform_admin, owner connection, APP_ENV=local). Add the test when the app gains a user-update route"
)
def test_m6_4_app_user_update_path_still_works(app_engine: Engine) -> None:
    raise AssertionError("unreachable: skipped until the app has a runtime user-update path")
