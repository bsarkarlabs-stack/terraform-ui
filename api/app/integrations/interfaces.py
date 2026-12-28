"""Interfaces for later stages (B.3). Nothing here calls AWS, GitHub, Cursor or Terraform.

Each interface has a NotConfigured adapter. The adapters raise NotConfiguredError, so a route that depends on
a future integration fails clearly instead of pretending to succeed. The real adapters come with their stage:
AWS discovery (Stage D), request branch push (Stage F, owner-approved), plan review, approval and workflow
dispatch (Stage G, owner sign-off).
"""

from __future__ import annotations

from typing import Protocol


class NotConfiguredError(RuntimeError):
    """The integration exists as an interface but has no approved configuration yet."""


class AwsInventoryReader(Protocol):
    def list_resources(self, project_slug: str, account_label: str) -> list[dict[str, str]]: ...


class PlanReviewer(Protocol):
    def review(self, request_code: str, plan_sha256: str) -> dict[str, str]: ...


class ApprovalGate(Protocol):
    def is_approved(self, request_code: str, plan_sha256: str) -> bool: ...


class WorkflowDispatcher(Protocol):
    def dispatch(self, request_code: str, action: str) -> str: ...


class NotConfiguredAwsInventory:
    def list_resources(self, project_slug: str, account_label: str) -> list[dict[str, str]]:
        raise NotConfiguredError("AWS inventory is not configured (Stage D, owner-approved read role)")


class NotConfiguredPlanReviewer:
    def review(self, request_code: str, plan_sha256: str) -> dict[str, str]:
        raise NotConfiguredError("plan review is not configured (Stage G)")


class NotConfiguredApprovalGate:
    def is_approved(self, request_code: str, plan_sha256: str) -> bool:
        raise NotConfiguredError("approval gate is not configured (Stage G)")


class NotConfiguredWorkflowDispatcher:
    def dispatch(self, request_code: str, action: str) -> str:
        raise NotConfiguredError("GitHub workflow dispatch is not configured (Stage G, owner-approved)")


class BackgroundExecutor(Protocol):
    """Starts agent work without a person in the IDE (B.5). Manual IDE execution is the only mode today."""

    def start(self, request_code: str, project_slug: str) -> str: ...


class DeploymentResultReader(Protocol):
    def read(self, request_code: str) -> dict[str, str]: ...


class NotConfiguredBackgroundExecutor:
    def start(self, request_code: str, project_slug: str) -> str:
        raise NotConfiguredError("background agent execution is not configured (later stage, owner-approved)")


class NotConfiguredDeploymentResult:
    def read(self, request_code: str) -> dict[str, str]:
        raise NotConfiguredError("deployment results are not configured (Stage G)")
