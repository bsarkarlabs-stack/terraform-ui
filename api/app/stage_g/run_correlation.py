"""Run correlation for protected dispatches (G01).

A run is registered from the dispatch receipt and the dispatch request. Its callback must match the run id, the
correlation id, the exact source commit and the workflow ref. An unknown run, a mismatched correlation id and a
secret-like value in a callback are each refused, and a refused callback changes nothing.

Callbacks carry only a fixed outcome and integer plan counts. They hold no raw plan, no state and no free text.
"""

from __future__ import annotations

import threading
from collections.abc import Mapping
from dataclasses import dataclass, replace

from app.stage_g.workflow_dispatch import (
    CORRELATION_ID,
    DispatchReceipt,
    DispatchRefusedError,
    DispatchRequest,
    SecretInPayloadError,
    refuse_secret_payload,
)

OUTCOMES = frozenset({"succeeded", "failed"})
SUMMARY_KEYS = frozenset({"create", "change", "replace", "destroy"})


class UnknownRunError(Exception):
    """No run is registered under that run id."""

    def __init__(self) -> None:
        super().__init__("unknown run")


class CorrelationMismatchError(Exception):
    """A callback does not match the registered run. `field` names the mismatched value, never its content."""

    def __init__(self, field: str) -> None:
        super().__init__(f"correlation mismatch: {field}")
        self.field = field


class CallbackRefusedError(Exception):
    """A callback is refused for a fixed reason: duplicate, outcome or summary."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"callback refused: {reason}")
        self.reason = reason


@dataclass(frozen=True)
class RunRecord:
    run_id: int
    request_id: str
    correlation_id: str
    source_sha: str
    ref: str
    status: str = "dispatched"
    outcome: str | None = None
    summary: Mapping[str, int] | None = None


@dataclass(frozen=True)
class RunCallback:
    run_id: int
    correlation_id: str
    source_sha: str
    ref: str
    outcome: str
    summary: Mapping[str, int]


class RunRegistry:
    """In-memory registry for the simulated runs. Thread safe. Persistence is G03's concern."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._runs: dict[int, RunRecord] = {}
        self._by_correlation: dict[str, int] = {}

    def register(self, receipt: DispatchReceipt, request: DispatchRequest) -> RunRecord:
        """Record a dispatch. The receipt and the request must agree on correlation id, source commit and ref."""
        if not CORRELATION_ID.fullmatch(receipt.correlation_id):
            raise CorrelationMismatchError("correlation id")
        if receipt.correlation_id != request.inputs.get("correlation_id"):
            raise CorrelationMismatchError("correlation id")
        if receipt.source_sha != request.inputs.get("source_sha"):
            raise CorrelationMismatchError("source sha")
        if receipt.ref != request.ref:
            raise CorrelationMismatchError("workflow ref")
        record = RunRecord(
            run_id=receipt.run_id,
            request_id=request.inputs.get("request_id", ""),
            correlation_id=receipt.correlation_id,
            source_sha=receipt.source_sha,
            ref=receipt.ref,
        )
        with self._lock:
            if receipt.run_id in self._runs or receipt.correlation_id in self._by_correlation:
                raise DispatchRefusedError("duplicate dispatch")
            self._runs[record.run_id] = record
            self._by_correlation[record.correlation_id] = record.run_id
        return record

    def get(self, run_id: int) -> RunRecord:
        with self._lock:
            record = self._runs.get(run_id)
        if record is None:
            raise UnknownRunError()
        return record

    def by_correlation(self, correlation_id: str) -> RunRecord:
        with self._lock:
            run_id = self._by_correlation.get(correlation_id)
            record = self._runs.get(run_id) if run_id is not None else None
        if record is None:
            raise UnknownRunError()
        return record

    def record_callback(self, callback: RunCallback) -> RunRecord:
        """Verify a callback against its run and store the sanitized outcome. A refusal leaves the run unchanged."""
        with self._lock:
            record = self._runs.get(callback.run_id)
            if record is None:
                raise UnknownRunError()
            refuse_secret_payload(
                {
                    "correlation_id": callback.correlation_id,
                    "source_sha": callback.source_sha,
                    "ref": callback.ref,
                    "outcome": callback.outcome,
                    "summary": dict(callback.summary),
                }
            )
            if callback.correlation_id != record.correlation_id:
                raise CorrelationMismatchError("correlation id")
            if callback.source_sha != record.source_sha:
                raise CorrelationMismatchError("source sha")
            if callback.ref != record.ref:
                raise CorrelationMismatchError("workflow ref")
            if record.status != "dispatched":
                raise CallbackRefusedError("duplicate callback")
            if callback.outcome not in OUTCOMES:
                raise CallbackRefusedError("outcome")
            summary = _checked_summary(callback.summary)
            updated = replace(record, status="called_back", outcome=callback.outcome, summary=summary)
            self._runs[record.run_id] = updated
            return updated


def _checked_summary(summary: Mapping[str, int]) -> dict[str, int]:
    if set(summary) != SUMMARY_KEYS:
        raise CallbackRefusedError("summary")
    checked: dict[str, int] = {}
    for key in sorted(SUMMARY_KEYS):
        value = summary[key]
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise CallbackRefusedError("summary")
        checked[key] = value
    return checked


__all__ = [
    "CallbackRefusedError",
    "CorrelationMismatchError",
    "OUTCOMES",
    "RunCallback",
    "RunRecord",
    "RunRegistry",
    "SUMMARY_KEYS",
    "SecretInPayloadError",
    "UnknownRunError",
]
