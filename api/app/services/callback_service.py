"""Callback verification for simulated protected runs (G03).

A callback is verified by the G01 run registry: run id, correlation id, exact source commit, workflow ref, a single
callback per run, the fixed outcome and the fixed integer summary. Any refusal raises `CallbackRejected` with a
fixed reason and leaves the run unchanged.
"""

from __future__ import annotations

from app.stage_g.run_correlation import (
    CallbackRefusedError,
    CorrelationMismatchError,
    RunCallback,
    RunRecord,
    RunRegistry,
    UnknownRunError,
)
from app.stage_g.workflow_dispatch import SecretInPayloadError


class CallbackRejected(Exception):
    """A callback was refused. `reason` is a fixed string and never contains the submitted value."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"callback rejected: {reason}")
        self.reason = reason


def verify_callback(registry: RunRegistry, callback: RunCallback) -> RunRecord:
    """Return the updated run when the callback is accepted. Raise CallbackRejected otherwise."""
    try:
        return registry.record_callback(callback)
    except UnknownRunError as error:
        raise CallbackRejected("unknown run") from error
    except CorrelationMismatchError as error:
        raise CallbackRejected(error.field) from error
    except CallbackRefusedError as error:
        raise CallbackRejected(error.reason) from error
    except SecretInPayloadError as error:
        raise CallbackRejected("secret-like value") from error
