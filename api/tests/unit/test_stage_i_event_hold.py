"""Stage I: live events held by a long transaction (SI-10.1), T-SI-19.

A transaction can take a lower platform_events id and commit after a higher id is already visible.
stream_events holds the higher id until every transaction that was running when that id first
appeared has finished, then delivers in id order. The check uses real PostgreSQL 16 and the
runtime role, the same generator GET /api/v1/projects/{slug}/events/stream runs.
"""

from __future__ import annotations

import asyncio
import os
from typing import Any

import pytest
from sqlalchemy import Engine, insert

from app.db.schema import platform_events, project_memberships, projects
from app.routers.events_api import stream_events
from tests.db.conftest import app_engine, owner_engine  # noqa: F401  (PostgreSQL 16 fixtures)
from tests.db.helpers import admin_context, insert_user, uid

pytestmark = pytest.mark.skipif(
    not (os.environ.get("TEST_OWNER_DATABASE_URL") and os.environ.get("TEST_APP_DATABASE_URL")),
    reason="needs PostgreSQL 16 (Compose tests service)",
)


def _frame_id(frame: str) -> int:
    first_line = frame.split("\n")[0]
    assert first_line.startswith("id: "), frame
    return int(first_line[len("id: ") :])


def _event_ids(frames: list[str]) -> list[int]:
    """Ids of the event frames only (keep-alive comments are not events)."""
    return [_frame_id(frame) for frame in frames if "\nevent: " in frame]


def _project(engine: Engine) -> Any:
    slug = f"proj-{uid()}"
    login = f"user-{uid()}"
    with engine.begin() as conn:
        project_id = conn.execute(
            insert(projects).values(slug=slug, name="SI-19").returning(projects.c.id)
        ).scalar_one()
        user_id = insert_user(login, "SI-19")
        conn.execute(insert(project_memberships).values(project_id=project_id, user_id=user_id, role="admin"))
    return project_id


def _commit_event(engine: Engine, project_id: Any) -> int:
    with engine.begin() as conn:
        return int(
            conn.execute(
                insert(platform_events)
                .values(
                    project_id=project_id,
                    event_type="request.created",
                    actor_type="system",
                    actor_id="test",
                    payload={},
                )
                .returning(platform_events.c.id)
            ).scalar_one()
        )


@pytest.fixture
def engine(request: pytest.FixtureRequest) -> Engine:
    """The PostgreSQL engine of tests/db (owner migrations, runtime role)."""
    found: Engine = request.getfixturevalue("app_engine")
    return found


def test_events_held_by_a_long_transaction_are_delivered_in_id_order_after_commit(engine: Engine) -> None:
    project_id = _project(engine)
    with engine.connect() as slow:
        transaction = slow.begin()
        # The long transaction takes the lower id and does not commit yet.
        late_id = int(
            slow.execute(
                insert(platform_events)
                .values(
                    project_id=project_id,
                    event_type="request.claimed",
                    actor_type="system",
                    actor_id="test",
                    payload={},
                )
                .returning(platform_events.c.id)
            ).scalar_one()
        )
        # A second transaction takes a higher id and commits first.
        early_id = _commit_event(engine, project_id)
        assert early_id > late_id

        async def scenario() -> tuple[list[str], list[str]]:
            # keepalive_seconds is tiny, so each empty poll yields a keep-alive and the test can
            # observe the stream while the lower id is still uncommitted.
            stream = stream_events(
                engine,
                admin_context(engine, project_id),
                0,
                poll_seconds=0.001,
                keepalive_seconds=0.001,
                max_polls=60,
            )
            before = [await stream.__anext__() for _ in range(3)]
            transaction.commit()
            after = [frame async for frame in stream]
            return before, after

        before, after = asyncio.run(scenario())

    delivered_before = _event_ids(before)
    delivered_after = _event_ids(after)
    delivered = delivered_before + delivered_after

    # While the long transaction is open, the higher id is held: no event frame is sent.
    assert delivered_before == []
    # After the commit both ids are delivered, lower first, then higher. Nothing is skipped.
    assert delivered_after == [late_id, early_id]
    assert delivered == [late_id, early_id]
    # Each id is delivered once (no duplicate after the hold lifts).
    assert delivered.count(late_id) == 1
    assert delivered.count(early_id) == 1
