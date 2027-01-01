"""Plan execution boundary (G04). Two implementations, one interface.

- SimulatedPlanExecutor is the working path. It builds the simulated plan from the request facts. Every output is
  labelled simulated, and no Terraform runs.
- ProtectedAutomationPlanExecutor is the interface for future authorized real planning through protected automation.
  It is not connected in this release: it never calls Terraform, reads no state and holds no cloud credential. It fails
  the run with a fixed reason. It is selected only when the real_terraform_plan flag is on, and that flag stays off.

The caller never chooses the executor from request data. It comes from the flag, in one place (select_executor).
"""

from __future__ import annotations

from typing import Protocol

from app.services.simulated_plan import PlanRunFailed, PlanSource, SimulatedPlan, build_simulated_plan


class PlanExecutor(Protocol):
    mode: str

    def plan(self, source: PlanSource) -> SimulatedPlan: ...


class SimulatedPlanExecutor:
    mode = "simulated"

    def plan(self, source: PlanSource) -> SimulatedPlan:
        return build_simulated_plan(source)


class ProtectedAutomationPlanExecutor:
    mode = "protected_automation"

    def plan(self, source: PlanSource) -> SimulatedPlan:
        raise PlanRunFailed("protected_automation_not_connected")


def select_executor(real_planning_enabled: bool) -> PlanExecutor:
    return ProtectedAutomationPlanExecutor() if real_planning_enabled else SimulatedPlanExecutor()
