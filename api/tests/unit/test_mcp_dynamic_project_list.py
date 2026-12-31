"""Pending list follows the same project rule as claim: a project enabled in the database (mcp_enabled) is listed,
and a project that is neither in the static list nor enabled is not. Regression for the list reading only the static
allowlist, which hid every dynamically enabled project."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from app.domain.request_state import CLAIMABLE
from app.services.request_queue import RequestQueue
from app.store.requests import InMemoryRequestStore, demo_records


def _queue(records: list) -> RequestQueue:
    return RequestQueue(
        store=InMemoryRequestStore(records),
        workspaces=SimpleNamespace(),  # type: ignore[arg-type]  # no lease is open, so no workspace is touched
        allowed_projects=frozenset({"proj-demo"}),
        lease_ttl=timedelta(minutes=10),
        clock=lambda: datetime(2026, 12, 31, tzinfo=UTC),
        validation_min_interval=timedelta(0),
        project_enabled=lambda slug: slug == "cursor-new",
    )


def _claimable_base():
    return next(r for r in demo_records() if r.state in CLAIMABLE)


def test_enabled_project_is_listed_and_disabled_project_is_not() -> None:
    base = _claimable_base()
    enabled = base.with_changes(id="req-dyn-enabled", project_id="cursor-new")
    hidden = base.with_changes(id="req-dyn-hidden", project_id="other-project")
    queue = _queue([enabled, hidden])

    listed = {record.id for record in queue.list_pending()}

    assert "req-dyn-enabled" in listed
    assert "req-dyn-hidden" not in listed


def test_static_project_still_listed_without_a_database_flag() -> None:
    base = _claimable_base()
    static = base.with_changes(id="req-static", project_id="proj-demo")
    queue = _queue([static])

    assert {record.id for record in queue.list_pending()} == {"req-static"}
