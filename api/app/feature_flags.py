"""Feature flags for incomplete or dependency-sensitive features (D-035). Every flag is off by default.

`SBE_FEATURE_FLAGS` holds a comma list of names to turn on, for example `project_activation,connection_tests`.

Rules:
- An unknown name stops the start-up, so a typing mistake is never ignored.
- Outside APP_ENV=local and test, a flag can be on only when its feature is accepted (`accepted=True`). Laptop 1 sets
  that value after independent QA.
- A flag hides new behaviour. It never switches off an existing security check, permission or validation.
- With the flag off, a route answers 404 and a page shows no link or form for the feature.

Only Laptop 1 edits this file. Remove a flag, and the code that asks for it, once the feature is released.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from fastapi import HTTPException, Request


@dataclass(frozen=True)
class Feature:
    task: str
    summary: str
    accepted: bool = False


FEATURES: dict[str, Feature] = {
    "secret_input": Feature("I03", "Write-only secret input"),
    "token_rotation": Feature("I03", "Rotation of the MCP token"),
    "connection_tests": Feature("K03", "Simulated connection tests"),
    "project_activation": Feature("K04", "Project activation"),
    "ec2_pilot": Feature("H02", "Dedicated EC2 pilot eligibility (synthetic evidence only)"),
    "subnet_pilot": Feature("H01", "Private subnet pilot plan"),
    "validation_feedback": Feature("F06", "Validation feedback panel on the request page"),
    "cursor_context_panel": Feature("E02", "Read-only Cursor-side context of a request"),
    "plan_and_approval": Feature("G02", "Saved plan and approval"),
    "simulated_apply": Feature("G03", "Simulated apply"),
    "background_runs": Feature("J01", "Background executor"),
    "oidc_sign_in": Feature("J02", "Company sign-in"),
    "client_lifecycle": Feature("J02", "Second client and offboarding"),
    "agent_recovery": Feature("E04", "Recovery timeline after simulated agent loss (read only)"),
    "onboarding_edit": Feature("K05", "Onboarding edit and disconnect"),
    "onboarding_connections": Feature("K01", "Onboarding connection references panel"),
    "project_wizard": Feature("K00", "Create Project wizard (saved drafts, validation, create)"),
    "workspace_mode": Feature("D6", "Per-project workspace mode: git worktree of the linked source"),
    "aws_profile_status": Feature("C3", "AWS profile mapping status on the Accounts page (local file only)"),
    # Interface only: real planning through protected automation is not connected. Stays off (D-035).
    "real_terraform_plan": Feature("G04", "Real Terraform planning through protected automation (interface only)"),
}


def parse_feature_flags(raw: str, *, non_production: bool) -> frozenset[str]:
    """The enabled names. Raises ValueError for an unknown name or a feature that is not accepted yet."""
    names = frozenset(part.strip() for part in raw.split(",") if part.strip())
    unknown = sorted(names - FEATURES.keys())
    if unknown:
        raise ValueError(f"SBE_FEATURE_FLAGS has unknown names: {', '.join(unknown)}.")
    unaccepted = sorted(name for name in names if not FEATURES[name].accepted)
    if unaccepted and not non_production:
        raise ValueError(
            "SBE_FEATURE_FLAGS can turn on only accepted features outside APP_ENV=local or test: "
            f"{', '.join(unaccepted)}."
        )
    return names


def feature_enabled(request: Request, name: str) -> bool:
    if name not in FEATURES:
        raise KeyError(name)  # a mistake in the code, not in the request
    return name in request.app.state.app_settings.features


def require_feature(name: str) -> Callable[[Request], None]:
    """Route dependency: `dependencies=[Depends(require_feature("project_activation"))]`. Off answers 404."""
    if name not in FEATURES:
        raise KeyError(name)

    def check(request: Request) -> None:
        if not feature_enabled(request, name):
            raise HTTPException(status_code=404, detail="Not found")

    return check
