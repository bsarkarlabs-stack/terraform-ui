"""Project activation and routing preview (K04). Flag project_activation (off means 404).

Rules:
- Everything is keyed by the project id and the project slug. A display name is never a key, so two projects with the
  same name never share a target, stack, preview or activation (tenant isolation).
- A target is routable only when it is enabled, is not a fixture or simulated target, has an enabled AWS account
  reference whose connection is verified, and has at least one enabled stack whose repository connection is active.
- A fixture or simulated target can never be activated as a live target. The reason is always given in plain words.
- The preview lists, for every target and stack, the route a change would take, and each open change with the route
  it would use. Activation must name the digest of the preview the caller reviewed. A changed routing is stale.
- Each activated target writes one `target.activate` audit row in the same transaction. The digest goes in the
  allow-listed `code` field, so no free text or account data is stored.

The pure functions (build_preview, evaluate_activation) take plain rows and need no database. The database functions
(load_snapshot, read_activation_digests, activate_targets) only read or write the tables for one project id.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Iterable
from dataclasses import asdict, dataclass, replace
from typing import Literal

from sqlalchemy import Connection, select

from app.db.schema import (
    OPEN_REQUEST_STATES,
    audit_events,
    aws_accounts,
    repository_connections,
    requests,
    stacks,
    targets,
)
from app.services.audit import record

RouteStatus = Literal["routable", "blocked"]

# Substrings that mark a target or account reference as a fixture or simulated target (checked case-insensitively).
FIXTURE_MARKERS: tuple[str, ...] = ("fixture", "simulat", "mock", "sandbox", "sim-", "acct-sim")
ACTIVATE_ACTION = "target.activate"
PREVIEW_CHANGE_LIMIT = 200

REASON_DISABLED_TARGET = "The target is disabled."
REASON_FIXTURE = "This target is a fixture or simulated target. A fixture can never be activated as a live target."
REASON_NO_ACCOUNT = "The target has no AWS account reference."
REASON_ACCOUNT_DISABLED = "The AWS account reference is disabled."
REASON_UNVERIFIED_ACCOUNT = "The AWS account reference is not verified."
REASON_NO_STACK = "No enabled stack is mapped to this target."
REASON_STACK_DISABLED = "The stack is disabled."
REASON_NO_REPOSITORY = "The stack has no repository connection."
REASON_UNVERIFIED_REPOSITORY = "The stack's repository connection is not verified."
REASON_DISABLED_REPOSITORY = "The stack's repository connection is disabled."
REASON_NO_STACK_SELECTED = "The change has no stack selected."


@dataclass(frozen=True)
class TargetRow:
    id: uuid.UUID
    key: str
    label: str
    environment: str
    status: str
    account_label: str | None
    account_ref: str | None
    account_status: str | None
    connection_status: str | None


@dataclass(frozen=True)
class StackRow:
    id: uuid.UUID
    target_id: uuid.UUID
    source_dir: str
    state_key_ref: str | None
    status: str
    repository_label: str | None
    repository_status: str | None


@dataclass(frozen=True)
class RequestRow:
    code: str
    state: str
    target_id: uuid.UUID
    stack_id: uuid.UUID | None


@dataclass(frozen=True)
class Snapshot:
    project_id: uuid.UUID
    project_slug: str
    targets: tuple[TargetRow, ...]
    stacks: tuple[StackRow, ...]
    requests: tuple[RequestRow, ...]


@dataclass(frozen=True)
class Route:
    target_key: str
    target_label: str
    environment: str
    stack_source_dir: str | None
    state_key_ref: str | None
    repository_label: str | None
    status: RouteStatus
    reason: str | None


@dataclass(frozen=True)
class Change:
    code: str
    state: str
    target_key: str
    stack_source_dir: str | None
    status: RouteStatus
    reason: str | None


@dataclass(frozen=True)
class Preview:
    project_slug: str
    digest: str
    routes: tuple[Route, ...]
    changes: tuple[Change, ...]
    changes_total: int
    eligible_target_keys: tuple[str, ...]
    active_target_keys: tuple[str, ...] = ()
    stale_activation: bool = False


@dataclass(frozen=True)
class Refusal:
    target_key: str
    reason: str


@dataclass(frozen=True)
class ActivationOutcome:
    ok: bool
    code: str | None
    activated_target_keys: tuple[str, ...]
    refused: tuple[Refusal, ...]


def is_fixture(*values: str | None) -> bool:
    """True when any name or reference of a target names a fixture or simulated target. The key, the display label,
    the account label and the account reference are all checked, so a fixture label on a normal key is refused too.
    An empty value never marks a fixture."""
    for value in values:
        lowered = (value or "").lower()
        if any(marker in lowered for marker in FIXTURE_MARKERS):
            return True
    return False


def _target_block(target: TargetRow) -> str | None:
    """The reason the target itself cannot route live, or None. Fixture is checked before the account, so the reason
    is clear even when the fixture account also has no verified connection."""
    if target.status != "active":
        return REASON_DISABLED_TARGET
    if is_fixture(target.key, target.label, target.account_label, target.account_ref):
        return REASON_FIXTURE
    if target.account_label is None:
        return REASON_NO_ACCOUNT
    if target.account_status != "active":
        return REASON_ACCOUNT_DISABLED
    if target.connection_status != "verified":
        return REASON_UNVERIFIED_ACCOUNT
    return None


def _stack_block(stack: StackRow) -> str | None:
    if stack.status != "active":
        return REASON_STACK_DISABLED
    if stack.repository_label is None:
        return REASON_NO_REPOSITORY
    if stack.repository_status == "disabled":
        return REASON_DISABLED_REPOSITORY
    if stack.repository_status != "active":
        return REASON_UNVERIFIED_REPOSITORY
    return None


def _digest(project_id: uuid.UUID, slug: str, routes: Iterable[Route], changes: Iterable[Change]) -> str:
    payload = {
        "project_id": str(project_id),
        "project_slug": slug,
        "routes": [asdict(route) for route in routes],
        "changes": [asdict(change) for change in changes],
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def build_preview(snapshot: Snapshot) -> Preview:
    """The routing for one project. Pure: it reads only the rows in the snapshot."""
    target_by_id = {target.id: target for target in snapshot.targets}
    stacks_by_target: dict[uuid.UUID, list[StackRow]] = {}
    for stack in snapshot.stacks:
        stacks_by_target.setdefault(stack.target_id, []).append(stack)

    routes: list[Route] = []
    route_by_key: dict[tuple[uuid.UUID, uuid.UUID | None], Route] = {}
    eligible: set[str] = set()
    for target in sorted(snapshot.targets, key=lambda row: row.key):
        target_reason = _target_block(target)
        target_stacks = sorted(stacks_by_target.get(target.id, []), key=lambda row: row.source_dir)
        if not target_stacks:
            route = Route(
                target.key,
                target.label,
                target.environment,
                None,
                None,
                None,
                "blocked",
                target_reason or REASON_NO_STACK,
            )
            routes.append(route)
            route_by_key[(target.id, None)] = route
            continue
        for stack in target_stacks:
            reason = target_reason or _stack_block(stack)
            route = Route(
                target.key,
                target.label,
                target.environment,
                stack.source_dir,
                stack.state_key_ref,
                stack.repository_label,
                "blocked" if reason else "routable",
                reason,
            )
            routes.append(route)
            route_by_key[(target.id, stack.id)] = route
            if reason is None:
                eligible.add(target.key)

    all_changes: list[Change] = []
    for request in sorted(snapshot.requests, key=lambda row: row.code):
        change_target = target_by_id.get(request.target_id)
        if change_target is None:
            continue  # a change of another project (or a missing target): it is never routed or shown here
        change_route = route_by_key.get((request.target_id, request.stack_id))
        if change_route is None:
            # A change with a stack that is not mapped to its target. It has no route until it names a mapped stack.
            reason = _target_block(change_target) or REASON_NO_STACK_SELECTED
            all_changes.append(Change(request.code, request.state, change_target.key, None, "blocked", reason))
        else:
            all_changes.append(
                Change(
                    request.code,
                    request.state,
                    change_route.target_key,
                    change_route.stack_source_dir,
                    change_route.status,
                    change_route.reason,
                )
            )

    routes_tuple = tuple(routes)
    changes_tuple = tuple(all_changes[:PREVIEW_CHANGE_LIMIT])
    return Preview(
        project_slug=snapshot.project_slug,
        digest=_digest(snapshot.project_id, snapshot.project_slug, routes_tuple, all_changes),
        routes=routes_tuple,
        changes=changes_tuple,
        changes_total=len(all_changes),
        eligible_target_keys=tuple(sorted(eligible)),
    )


def evaluate_activation(
    preview: Preview, *, requested_keys: Iterable[str], preview_digest: str
) -> tuple[str | None, tuple[Refusal, ...]]:
    """The refusal code and the per-target refusals for one activation request. (None, ()) means it may proceed.

    stale_preview: the caller reviewed another routing. not_eligible: a named target is not routable (fixture,
    unverified, disabled, or without a stack). The caller must name at least one target that is in the project."""
    if preview_digest != preview.digest:
        return "stale_preview", ()
    known = {route.target_key for route in preview.routes}
    refused: list[Refusal] = []
    for key in sorted(set(requested_keys)):
        if key not in known:
            return "unknown_target", (Refusal(key, "This target is not in the project."),)
        if key not in preview.eligible_target_keys:
            reason = (
                next((route.reason for route in preview.routes if route.target_key == key and route.reason), None)
                or REASON_NO_STACK
            )
            refused.append(Refusal(key, reason))
    if refused:
        return "not_eligible", tuple(refused)
    return None, ()


def load_snapshot(conn: Connection, project_id: uuid.UUID, project_slug: str) -> Snapshot:
    """Every row of one project. Each query filters by the project id, never by name."""
    target_rows = conn.execute(
        select(
            targets.c.id,
            targets.c.key,
            targets.c.label,
            targets.c.environment,
            targets.c.status,
            aws_accounts.c.label.label("account_label"),
            aws_accounts.c.account_ref,
            aws_accounts.c.status.label("account_status"),
            aws_accounts.c.connection_status,
        )
        .select_from(targets.outerjoin(aws_accounts, targets.c.aws_account_id == aws_accounts.c.id))
        .where(targets.c.project_id == project_id)
        .order_by(targets.c.key)
    ).all()
    stack_rows = conn.execute(
        select(
            stacks.c.id,
            stacks.c.target_id,
            stacks.c.source_dir,
            stacks.c.state_key_ref,
            stacks.c.status,
            repository_connections.c.label.label("repository_label"),
            repository_connections.c.status.label("repository_status"),
        )
        .select_from(
            stacks.outerjoin(repository_connections, stacks.c.repository_connection_id == repository_connections.c.id)
        )
        .where(stacks.c.project_id == project_id)
        .order_by(stacks.c.source_dir)
    ).all()
    request_rows = conn.execute(
        select(requests.c.code, requests.c.state, requests.c.target_id, requests.c.stack_id).where(
            requests.c.project_id == project_id, requests.c.state.in_(OPEN_REQUEST_STATES)
        )
    ).all()
    return Snapshot(
        project_id=project_id,
        project_slug=project_slug,
        targets=tuple(
            TargetRow(
                id=row.id,
                key=row.key,
                label=row.label,
                environment=row.environment,
                status=row.status,
                account_label=row.account_label,
                account_ref=row.account_ref,
                account_status=row.account_status,
                connection_status=row.connection_status,
            )
            for row in target_rows
        ),
        stacks=tuple(
            StackRow(
                id=row.id,
                target_id=row.target_id,
                source_dir=row.source_dir,
                state_key_ref=row.state_key_ref,
                status=row.status,
                repository_label=row.repository_label,
                repository_status=row.repository_status,
            )
            for row in stack_rows
        ),
        requests=tuple(
            RequestRow(code=row.code, state=row.state, target_id=row.target_id, stack_id=row.stack_id)
            for row in request_rows
        ),
    )


def read_activation_digests(conn: Connection, project_id: uuid.UUID) -> dict[str, set[str]]:
    """For each target key of this project, the digests it was activated under."""
    rows = conn.execute(
        select(audit_events.c.target_id, audit_events.c.detail).where(
            audit_events.c.project_id == project_id,
            audit_events.c.action == ACTIVATE_ACTION,
            audit_events.c.outcome == "allowed",
        )
    ).all()
    digests: dict[str, set[str]] = {}
    for row in rows:
        code = (row.detail or {}).get("code")
        if row.target_id and isinstance(code, str):
            digests.setdefault(row.target_id, set()).add(code)
    return digests


def with_activation(preview: Preview, digests_by_target: dict[str, set[str]]) -> Preview:
    """Mark the targets activated under exactly this routing. A target activated under an older routing is stale."""
    active = tuple(key for key in preview.eligible_target_keys if preview.digest in digests_by_target.get(key, set()))
    known = {route.target_key for route in preview.routes}
    # Stale: a target was activated under an older routing and is not activated under this one.
    stale = any(
        key in known and digests and preview.digest not in digests and key not in active
        for key, digests in digests_by_target.items()
    )
    return replace(preview, active_target_keys=active, stale_activation=stale)


def activate_targets(
    conn: Connection,
    *,
    project_id: uuid.UUID,
    actor_login: str,
    preview: Preview,
    preview_digest: str,
    target_keys: Iterable[str],
) -> ActivationOutcome:
    """Activate the named targets under the reviewed routing. A refusal writes one denied row and changes nothing."""
    keys = sorted(set(target_keys))
    code, refused = evaluate_activation(preview, requested_keys=keys, preview_digest=preview_digest)
    if code is not None:
        record(
            conn,
            project_id=project_id,
            actor_type="user",
            actor_id=actor_login,
            action=ACTIVATE_ACTION,
            outcome="denied",
            target_type="project",
            target_id=preview.project_slug,
            detail={"code": code, "count": len(refused)},
        )
        return ActivationOutcome(False, code, (), refused)
    for key in keys:
        routable = sum(1 for route in preview.routes if route.target_key == key and route.status == "routable")
        record(
            conn,
            project_id=project_id,
            actor_type="user",
            actor_id=actor_login,
            action=ACTIVATE_ACTION,
            outcome="allowed",
            target_type="target",
            target_id=key,
            detail={"code": preview.digest, "count": routable},
        )
    return ActivationOutcome(True, None, tuple(keys), ())
