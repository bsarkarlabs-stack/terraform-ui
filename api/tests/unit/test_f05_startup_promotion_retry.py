"""F05 startup recovery: a Validated request is handed to the validation callable again, nothing else is.

The callable reuses a stored pass and the existing req/<code> branch (see ValidationPipeline.__call__), so this test
only checks which records are handed over. It uses fakes and no database.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app import mcp_server
from app.domain.request_state import RequestState


class _Store:
    def __init__(self, records: list[object]) -> None:
        self._records = records

    def list_all(self) -> list[object]:
        return list(self._records)


def _record(code: str, state: RequestState) -> SimpleNamespace:
    return SimpleNamespace(id=code, state=state)


def test_only_validated_requests_are_handed_over(monkeypatch: pytest.MonkeyPatch) -> None:
    handed: list[str] = []

    def fake_start(validate, queue, record, engine) -> str:  # noqa: ANN001 - test double
        handed.append(record.id)
        return "queued"

    monkeypatch.setattr(mcp_server, "_start_validation", fake_start)
    queue = SimpleNamespace(
        _store=_Store(
            [
                _record("req-a", RequestState.VALIDATED),
                _record("req-b", RequestState.CODE_READY),
                _record("req-c", RequestState.VALIDATED),
                _record("req-d", RequestState.REJECTED),
            ]
        )
    )
    count = mcp_server.retry_validated_promotions(queue, lambda request: None, object())  # type: ignore[arg-type]
    assert handed == ["req-a", "req-c"]
    assert count == 2


def test_nothing_happens_without_validation_or_database(monkeypatch: pytest.MonkeyPatch) -> None:
    def must_not_run(*args: object) -> str:
        raise AssertionError("no hand-off expected")

    monkeypatch.setattr(mcp_server, "_start_validation", must_not_run)
    queue = SimpleNamespace(_store=_Store([_record("req-a", RequestState.VALIDATED)]))
    assert mcp_server.retry_validated_promotions(queue, None, object()) == 0  # type: ignore[arg-type]
    assert mcp_server.retry_validated_promotions(queue, lambda request: None, None) == 0  # type: ignore[arg-type]


def test_refused_hand_off_is_not_counted(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mcp_server, "_start_validation", lambda *args: "not_run")
    queue = SimpleNamespace(_store=_Store([_record("req-a", RequestState.VALIDATED)]))
    assert mcp_server.retry_validated_promotions(queue, lambda request: None, object()) == 0  # type: ignore[arg-type]
