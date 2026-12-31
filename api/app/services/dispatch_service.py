"""Simulated protected-workflow dispatch for G03 (builds on the G01 contract).

The binding and the expectation are checked by `build_dispatch` before anything is sent. The dummy workflow is
in memory and makes no network call. The receipt is registered in the G01 run registry, so every later callback
is verified against the exact run id, correlation id, source commit and workflow ref.

Refusals carry the fixed reason of the underlying G01 check. No submitted value is echoed.
"""

from __future__ import annotations

from app.stage_g.run_correlation import RunRecord, RunRegistry
from app.stage_g.source_binding import Expectation, SourceBinding
from app.stage_g.workflow_dispatch import DummyProtectedWorkflow, build_dispatch


class SimulatedDispatcher:
    """Dispatches one protected run to the dummy workflow and registers it. Simulated only."""

    def __init__(self, workflow: DummyProtectedWorkflow, registry: RunRegistry) -> None:
        self._workflow = workflow
        self._registry = registry

    @property
    def registry(self) -> RunRegistry:
        return self._registry

    def dispatch(
        self,
        binding: SourceBinding,
        expectation: Expectation,
        *,
        request_id: str,
        correlation_id: str,
        secret_reference: str,
        reference_project: str = "",
    ) -> RunRecord:
        request = build_dispatch(
            binding,
            expectation,
            request_id=request_id,
            correlation_id=correlation_id,
            secret_reference=secret_reference,
            reference_project=reference_project,
        )
        receipt = self._workflow.dispatch(request)
        return self._registry.register(receipt, request)
