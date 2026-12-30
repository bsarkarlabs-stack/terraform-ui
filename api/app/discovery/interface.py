"""Scoped read-only discovery interface (phase 02d, D01 / T-D01).

One call covers one project, one target, one account reference and one region, plus that project's Terraform
source. The interface denies a result instead of accepting it when:

- the read role is missing
- the bound connection scope does not match the requested scope
- the source revision or the observation is stale
- AWS throttles the call
- any collector returns a partial response

A denied result carries no AWS items and no Terraform declarations. Terraform state files are never opened.
AWS traffic goes only through the read-only collector passed in (or `discover_aws_inventory`).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Final

from app.discovery.terraform_source import DiscoveryResult, discover_terraform_source, read_source_revision
from app.integrations.aws_discovery import (
    AwsDiscoveryResult,
    CollectorOutcome,
    DiscoveredItem,
    DiscoveryConfigError,
    discover_aws_inventory,
    validate_region,
    validate_role_ref,
)
from app.integrations.interfaces import NotConfiguredError

THROTTLE_CODES: Final[frozenset[str]] = frozenset(
    {
        "RequestLimitExceeded",
        "Throttling",
        "ThrottlingException",
        "RequestThrottled",
        "SlowDown",
        "EC2ThrottledException",
        "ThrottledException",
    }
)
DEFAULT_MAX_AGE: Final = timedelta(minutes=60)

Collector = Callable[..., AwsDiscoveryResult]


@dataclass(frozen=True)
class DiscoveryScope:
    project_id: str
    target_id: str
    account_ref: str
    region: str


@dataclass(frozen=True)
class ScopedDiscoveryResult:
    """The outcome of one scoped discovery. `status` is `succeeded` or `denied`. A denied result is empty."""

    scope: DiscoveryScope
    status: str
    deny_reason: str | None
    error_code: str | None
    aws_items: tuple[DiscoveredItem, ...]
    terraform: DiscoveryResult | None
    source_revision: str | None
    outcomes: tuple[CollectorOutcome, ...] = ()


def _denied(scope: DiscoveryScope, reason: str, error_code: str | None = None) -> ScopedDiscoveryResult:
    return ScopedDiscoveryResult(
        scope=scope,
        status="denied",
        deny_reason=reason,
        error_code=error_code,
        aws_items=(),
        terraform=None,
        source_revision=None,
        outcomes=(),
    )


def _is_throttled(result: AwsDiscoveryResult) -> bool:
    if result.error_code in THROTTLE_CODES:
        return True
    return any(outcome.error_code in THROTTLE_CODES for outcome in result.outcomes)


def _is_partial(result: AwsDiscoveryResult) -> bool:
    if result.status == "partial":
        return True
    return any(not outcome.complete and outcome.pages > 0 for outcome in result.outcomes)


def _session_region(session: Any) -> str | None:
    region = getattr(session, "region_name", None)
    return region if isinstance(region, str) else None


def run_scoped_discovery(
    scope: DiscoveryScope,
    *,
    read_role_ref: str | None,
    session: Any | None = None,
    source_root: Path | None = None,
    bound_scope: DiscoveryScope | None = None,
    expected_revision: str | None = None,
    cached_observed_at: datetime | None = None,
    now: datetime | None = None,
    max_age: timedelta | None = None,
    ami_name_pattern: str = "sbe-*",
    page_size: int | None = None,
    collect: Collector | None = None,
) -> ScopedDiscoveryResult:
    """Discover AWS inventory and Terraform metadata for exactly `scope`. Denies rather than returning a mixed,
    stale, throttled or partial payload."""
    if bound_scope is not None and bound_scope != scope:
        return _denied(scope, "cross_scope")

    # Missing role is decided before region validation. The demo seed uses mock-region and no read role
    # (T-D10-02); that run must end NotConfigured, not cross_scope, and it never reaches AWS.
    if read_role_ref is None or not str(read_role_ref).strip():
        return _denied(scope, "missing_role")
    try:
        validate_role_ref(read_role_ref)
    except DiscoveryConfigError:
        return _denied(scope, "missing_role")

    try:
        validate_region(scope.region)
    except DiscoveryConfigError:
        return _denied(scope, "cross_scope")

    clock = now if now is not None else datetime.now(UTC)
    age_limit = max_age if max_age is not None else DEFAULT_MAX_AGE
    if cached_observed_at is not None:
        observed = (
            cached_observed_at if cached_observed_at.tzinfo is not None else cached_observed_at.replace(tzinfo=UTC)
        )
        current = clock if clock.tzinfo is not None else clock.replace(tzinfo=UTC)
        if current - observed > age_limit:
            return _denied(scope, "stale")

    if session is not None:
        session_region = _session_region(session)
        if session_region is not None and session_region != scope.region:
            return _denied(scope, "cross_scope")

    collector = collect or discover_aws_inventory
    try:
        if collect is None:
            if session is None:
                return _denied(scope, "missing_role")
            aws_result = collector(session, scope.region, ami_name_pattern=ami_name_pattern, page_size=page_size)
        else:
            aws_result = collector(session, scope.region, ami_name_pattern=ami_name_pattern, page_size=page_size)
    except NotConfiguredError:
        return _denied(scope, "missing_role")
    except DiscoveryConfigError:
        return _denied(scope, "failed", "InvalidConfig")

    if _is_throttled(aws_result):
        return _denied(scope, "throttled", aws_result.error_code)
    if _is_partial(aws_result):
        return _denied(scope, "partial", aws_result.error_code)
    if aws_result.status != "succeeded":
        reason = "missing_role" if aws_result.error_code in {"UnauthorizedOperation", "AccessDenied"} else "failed"
        return _denied(scope, reason, aws_result.error_code)

    terraform: DiscoveryResult | None = None
    revision: str | None = None
    if source_root is not None:
        revision = read_source_revision(source_root)
        if expected_revision is not None and revision != expected_revision:
            return _denied(scope, "stale")
        terraform = discover_terraform_source(source_root)
    elif expected_revision is not None:
        return _denied(scope, "stale")

    return ScopedDiscoveryResult(
        scope=scope,
        status="succeeded",
        deny_reason=None,
        error_code=None,
        aws_items=aws_result.items,
        terraform=terraform,
        source_revision=revision,
        outcomes=aws_result.outcomes,
    )
