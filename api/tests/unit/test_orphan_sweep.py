"""The recovery pass keeps going when one orphan workspace folder cannot be removed (phase C, B.6 follow-up).

Before the fix, one PermissionError stopped the loop, so the folders after it were never recovered, and the pass
failed on every interval. Now the folder is skipped and logged once.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

import pytest

from app.services.request_queue import RequestQueue
from app.store.requests import InMemoryRequestStore, demo_records

T0 = datetime(2026, 12, 29, 10, 0, tzinfo=UTC)


class FakeClock:
    def __call__(self) -> datetime:
        return T0


@dataclass
class OrphanWorkspaces:
    folders: list[str]
    locked: set[str] = field(default_factory=set)
    removed: list[str] = field(default_factory=list)

    def list_request_folders(self) -> list[str]:
        return list(self.folders)

    def remove(self, request_id: str) -> None:
        if request_id in self.locked:
            raise PermissionError(13, "Permission denied", request_id)
        self.removed.append(request_id)


def _queue(workspaces: OrphanWorkspaces) -> RequestQueue:
    return RequestQueue(
        store=InMemoryRequestStore(demo_records()),
        workspaces=workspaces,  # type: ignore[arg-type]
        allowed_projects=frozenset({"proj-demo"}),
        lease_ttl=timedelta(minutes=15),
        clock=FakeClock(),
    )


def test_unremovable_orphan_is_skipped_and_the_others_are_still_removed() -> None:
    workspaces = OrphanWorkspaces(folders=["req-0001", "req-0002", "req-0003"], locked={"req-0002"})
    result = _queue(workspaces).sweep_all()
    assert workspaces.removed == ["req-0001", "req-0003"]
    assert result["orphans_removed"] == 2


def test_unremovable_orphan_is_logged_once_across_passes(caplog: pytest.LogCaptureFixture) -> None:
    workspaces = OrphanWorkspaces(folders=["req-0002"], locked={"req-0002"})
    queue = _queue(workspaces)
    with caplog.at_level(logging.WARNING, logger="sbe.queue"):
        queue.sweep_all()
        queue.sweep_all()
        queue.sweep_all()
    warnings = [record for record in caplog.records if "req-0002" in record.getMessage()]
    assert len(warnings) == 1
    assert queue.sweep_all()["orphans_removed"] == 0
