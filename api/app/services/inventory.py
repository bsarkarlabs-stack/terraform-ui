"""Discovery runs and the inventory (phase 02d, D.5). Business rules only; the router handles HTTP.

- start_run: one run per (project, Idempotency-Key). The same key with the same target is a replay and returns the
  existing run. The same key with another target is a conflict. Only admins and requesters may start a run. The run
  row and its audit event (`discovery.run.start`) are written in the same transaction.
- execute_run: the background part, run by the process that accepted the request. One run at a time per target
  (_target_lock, R1): a hung collector blocks only its own target, and the collector call has a timeout
  (COLLECT_TIMEOUT_SECONDS, recorded as `Timeout`). It reads AWS only through the read-only client in
  app/integrations/aws_discovery.py, turns the collector outcomes into per-type scan states, calls reconcile() (D.4)
  and stores the rows. The rules are not repeated here.
- B6: the Terraform source is the project's own, resolved per run by resolve_project_source (H5, project_source_root).
  SBE_SOURCE_REPO is never read for a project that has a repository connection.
- B7: after a succeeded scan of a type, an AWS-only row of that type that the run did not see is stored as
  not_deployed (its observed_run_id stays, so the last sighting remains visible).
- R6: sweep_stale_runs moves runs that are still `running` after STALE_RUN_MINUTES to failed with error_code
  `Interrupted`. The scheduler calls it on every tick.
- D.3 persistence: execute_run also reads the target's Terraform source (a local path, read-only,
  no subprocess). Its declarations go to reconcile() with the source scan per stack, and the Terraform rows are stored
  with stack, address, source revision (40-hex) and the source file as metadata (the repository is read from the stack
  when a modify request is checked, S4). A declaration has no cloud identifier yet, so its row is ownership managed
  and deployment not_verified (D.4 rule 2). Without a source every stack is `not_run`, so AWS items get ownership
  `unknown`, never `unmanaged` (D.4 rule 4).
- A resource that disappears from AWS is not deleted: sbe_app has no DELETE grant. Its row keeps the observed_run_id
  and observed_at of the last run that saw it, so a stale reference stays visible.

- D.8: start_scheduled_runs starts at most one run per target per slot (unique slot key; see that function). When a
  run finishes, _finish writes an `inventory.updated` platform event in the same transaction (project-scoped, payload
  with target key, run id, status and count only). The scheduler thread is app/services/inventory_scheduler.py.

Errors are stored as short codes (NotConfigured, InvalidConfig, InternalError, ...), never as messages.
"""

from __future__ import annotations

import contextlib
import hashlib
import inspect
import os
import re
import threading
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from sqlalchemy import Connection, Engine, Row, Subquery, Text, and_, cast, func, insert, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.auth.rbac import ProjectContext, target_allowed, visible_target_ids
from app.db.inventory import discovery_runs, inventory_items, request_inventory_refs, terraform_roots
from app.db.schema import (
    OPEN_REQUEST_STATES,
    aws_accounts,
    platform_events,
    repository_connections,
    requests,
    stacks,
    targets,
)
from app.discovery.config import ConnectionDetailError, local_source_path, resolve_project_source
from app.discovery.interface import DiscoveryScope, run_scoped_discovery
from app.discovery.reconcile import (
    AwsObservation,
    AwsScan,
    ReconciledResource,
    ReconcileScope,
    TerraformDeclaration,
    reconcile,
)
from app.discovery.source_registry import linked_path
from app.domain.inventory_verification import effective_status
from app.integrations.aws_discovery import (
    AwsDiscoveryResult,
    CatalogResult,
    DiscoveryConfigError,
    collect_instance_type_catalog,
    create_session,
)
from app.integrations.aws_profile import resolver_from_environment
from app.integrations.interfaces import NotConfiguredError
from app.services.audit import record
from app.services.connection_sources import connection_name_for_stack
from app.services.instance_type_catalog import CatalogCollector, refresh_catalog

if TYPE_CHECKING:  # the HCL parser is loaded only when a source is read (see _source_facts)
    from app.discovery.terraform_source import RootMetadata

AMI_NAME_PATTERN: Final = "sbe-*"
RUN_ROLES: Final[frozenset[str]] = frozenset({"admin", "requester"})
# R5: the idempotency keys of scheduled slots start with this prefix. A caller key must not, so the API refuses it.
SCHEDULER_KEY_PREFIX: Final = "slot:"
# R1: one lock per target, so a hung collector blocks only its own target (the old single RUN_LOCK blocked every
# project). The map is guarded by _TARGET_LOCKS_GUARD; a lock is created on first use and kept for the process.
_TARGET_LOCKS: dict[uuid.UUID, threading.Lock] = {}
_TARGET_LOCKS_GUARD = threading.Lock()
# R1: the longest the AWS collector may take before the run is failed with error_code `Timeout`. The boto3 client has
# its own read timeout and retries; this bound stops a call that never returns from holding the target.
COLLECT_TIMEOUT_SECONDS: Final = 300.0
# R6: a run still `running` after this many minutes was interrupted (the process died). It is well above the collector
# timeout, so a live run is never swept.
STALE_RUN_MINUTES: Final = 60

Collector = Callable[[str | None, str], AwsDiscoveryResult]


def _target_lock(target_id: Any) -> threading.Lock:
    key = uuid.UUID(str(target_id))
    with _TARGET_LOCKS_GUARD:
        return _TARGET_LOCKS.setdefault(key, threading.Lock())


@dataclass(frozen=True)
class StartResult:
    outcome: str  # created, replayed, denied, conflict, no_account, not_found
    run_id: uuid.UUID | None = None


def visible_active_target_id(conn: Connection, ctx: ProjectContext, target_key: str) -> uuid.UUID | None:
    """The active target of this project with this key, when the caller may read it. None when the key is unknown,
    the target is inactive, or the target is hidden from the caller (B.2). The three cases are not told apart."""
    target_id = visible_target_id_for_key(conn, ctx, target_key)
    if target_id is None:
        return None
    status = conn.execute(select(targets.c.status).where(targets.c.id == target_id)).scalar_one()
    return target_id if status == "active" else None


def refuse_hidden_target(conn: Connection, ctx: ProjectContext, target_key: str, permission: str) -> None:
    """Audit a request for a target the caller cannot see (unknown, inactive or hidden). The route answers 404 for all
    of them, so the caller learns nothing; the audit row is written in the same transaction (B.2, B.8)."""
    record(
        conn,
        project_id=ctx.project_id,
        actor_type="user",
        actor_id=ctx.identity.login,
        action="access.denied",
        outcome="denied",
        target_type="target",
        target_id=target_key,
        detail={"permission": permission, "role": "none"},
    )


def start_run(conn: Connection, ctx: ProjectContext, target_key: str, idempotency_key: str) -> StartResult:
    """Record a new run for the target, or return the existing run for the same key (see the module rules).

    Visibility comes first: an unknown or hidden target is not_found (404) whatever the caller's role. Only a visible
    target can answer denied (403), and only when the role lacks the permission."""
    target_id = visible_active_target_id(conn, ctx, target_key)
    if target_id is None:
        refuse_hidden_target(conn, ctx, target_key, "start_discovery")
        return StartResult("not_found")
    if ctx.role not in RUN_ROLES:
        record(
            conn,
            project_id=ctx.project_id,
            actor_type="user",
            actor_id=ctx.identity.login,
            action="access.denied",
            outcome="denied",
            target_type="target",
            target_id=target_key,
            detail={"permission": "start_discovery", "role": ctx.role},
        )
        return StartResult("denied")
    target = conn.execute(
        select(targets.c.id, targets.c.aws_account_id, targets.c.region_label).where(targets.c.id == target_id)
    ).first()
    if target is None:  # the target was visible a moment ago; keep the answer the same as an unknown key
        return StartResult("not_found")
    if not target_allowed(conn, ctx, target.id, "create_request", target_key):
        return StartResult("denied")
    account = None
    if target.aws_account_id is not None:
        account = conn.execute(
            select(aws_accounts.c.account_ref).where(
                aws_accounts.c.id == target.aws_account_id,
                aws_accounts.c.project_id == ctx.project_id,
            )
        ).first()
    if account is None:
        return StartResult("no_account")
    run_id = conn.execute(
        pg_insert(discovery_runs)
        .values(
            project_id=ctx.project_id,
            target_id=target.id,
            account_ref=account.account_ref,
            region=target.region_label,
            kind="aws",
            status="running",
            idempotency_key=idempotency_key,
            requested_by=ctx.identity.login[:64],
        )
        .on_conflict_do_nothing(constraint="uq_discovery_runs_project_key")
        .returning(discovery_runs.c.id)
    ).scalar_one_or_none()
    if run_id is not None:
        record(
            conn,
            project_id=ctx.project_id,
            actor_type="user",
            actor_id=ctx.identity.login,
            action="discovery.run.start",
            outcome="allowed",
            target_type="target",
            target_id=target_key,
            detail={"state": "running"},
        )
        return StartResult("created", uuid.UUID(str(run_id)))
    existing = conn.execute(
        select(discovery_runs.c.id, discovery_runs.c.target_id).where(
            discovery_runs.c.project_id == ctx.project_id,
            discovery_runs.c.idempotency_key == idempotency_key,
        )
    ).one()
    if existing.target_id != target.id:
        return StartResult("conflict")
    return StartResult("replayed", uuid.UUID(str(existing.id)))


def collect_aws(
    read_role_ref: str | None,
    region: str,
    *,
    scope: DiscoveryScope | None = None,
    bound_scope: DiscoveryScope | None = None,
    session: Any | None = None,
    source_root: Path | None = None,
    expected_revision: str | None = None,
    cached_observed_at: datetime | None = None,
    now: datetime | None = None,
    max_age: timedelta | None = None,
) -> AwsDiscoveryResult:
    """The live AWS collector. Discovery goes through `run_scoped_discovery` (T-D01).

    Missing role, a cross-scope request, a stale observation or revision, a throttle and a partial collector
    payload are denied: the result carries no AWS items. Until the owner approves a read role, the resolver
    raises NotConfiguredError, which this function still surfaces so a run is stored as NotConfigured.
    """
    requested = (
        DiscoveryScope(scope.project_id, scope.target_id, scope.account_ref, region)
        if scope is not None
        else DiscoveryScope("", "", "", region)
    )
    bound = bound_scope if bound_scope is not None else (scope if scope is not None else requested)

    live_session = session
    if live_session is None and read_role_ref is not None and str(read_role_ref).strip():
        try:
            live_session = create_session(resolver_from_environment(os.environ), read_role_ref, region)
        except NotConfiguredError:
            live_session = None

    scoped = run_scoped_discovery(
        requested,
        read_role_ref=read_role_ref,
        session=live_session,
        source_root=source_root,
        bound_scope=bound,
        expected_revision=expected_revision,
        cached_observed_at=cached_observed_at,
        now=now,
        max_age=max_age,
        ami_name_pattern=AMI_NAME_PATTERN,
    )
    if scoped.status == "denied":
        if scoped.deny_reason == "missing_role":
            raise NotConfiguredError("AWS read role is not set on the account")
        if scoped.deny_reason == "failed" and scoped.error_code == "InvalidConfig":
            raise DiscoveryConfigError("discovery configuration is invalid")
        return AwsDiscoveryResult(
            status="failed",
            error_code=scoped.error_code or scoped.deny_reason,
            items=(),
            outcomes=(),
        )
    return AwsDiscoveryResult(
        status="succeeded",
        error_code=None,
        items=scoped.aws_items,
        outcomes=scoped.outcomes,
    )


def collect_catalog(read_role_ref: str | None, region: str) -> CatalogResult:
    """The regional instance type catalog, read with the account's read role. Same resolver rules as collect_aws."""
    if read_role_ref is None:
        raise NotConfiguredError("AWS read role is not set on the account")
    session = create_session(resolver_from_environment(os.environ), read_role_ref, region)
    return collect_instance_type_catalog(session, region)


def _scan_states(result: AwsDiscoveryResult) -> dict[str, str]:
    states: dict[str, str] = {}
    for outcome in result.outcomes:
        if outcome.complete:
            states[outcome.resource_type] = "succeeded"
        elif outcome.pages > 0:
            states[outcome.resource_type] = "partial"
        else:
            states[outcome.resource_type] = "failed"
    return states


SourceResolver = Callable[[], Path | None]


def configured_source_root() -> Path | None:
    """SBE_SOURCE_REPO as a local path, or None when it is unset or not a local path (D1-2). Used for stack validation
    (project_admin_api); a discovery run uses project_source_root instead (B6)."""
    try:
        return local_source_path(os.environ.get("SBE_SOURCE_REPO"))
    except ConnectionDetailError:
        return None


def source_root_for_project(
    has_connection: bool, environ: Mapping[str, str], connection_source: str | None = None
) -> Path | None:
    """B6 / H5: the Terraform source root of one project, through resolve_project_source. A project with a repository
    connection never gets SBE_SOURCE_REPO. The schema stores no source reference on a connection yet (decision D6,
    open), so a connected project resolves to not configured: its AWS items get ownership unknown, never unmanaged."""
    return resolve_project_source(
        has_connection=has_connection, connection_source=connection_source, environ=environ
    ).path


def project_source_root(engine: Engine, project_id: uuid.UUID) -> Path | None:
    """The per-run source of a project (B6, D6). The linked registry name gives the path; none is stored."""
    with engine.connect() as conn:
        has_connection, name = connection_name_for_stack(conn, project_id, None)
    return source_root_for_project(has_connection, os.environ, linked_path(name, os.environ))


@dataclass(frozen=True)
class SourceFacts:
    """What the Terraform source gave one run: declarations, the source scan per stack, the commit and metadata.

    `metadata` maps (stack, address) to the source facts stored with the row (the relative file, the declared name).
    """

    declarations: tuple[TerraformDeclaration, ...] = ()
    source_scan: dict[str, str] = field(default_factory=dict)
    revision: str | None = None
    metadata: dict[tuple[str, str], dict[str, str]] = field(default_factory=dict)
    # GAP-5: the root metadata of each root stack (version constraints, provider names, lock file presence).
    roots: tuple[RootMetadata, ...] = ()
    # True only when this run actually read the Terraform source. A missing or unreadable source stays False, so a
    # later modify is not treated as stale merely because the source was not scanned.
    read: bool = False


def _stack_scan_states(stacks: list[str], errors: list[Any]) -> dict[str, str]:
    """The source scan state of each stack. An error inside a stack's folder makes only that stack partial. An error
    that no stack folder owns (a shared module, a file outside the stacks) cannot be attributed, so every stack is
    partial: a finding there is not proof that another stack is clean."""
    owned = sorted((stack for stack in stacks if stack != "."), key=len, reverse=True)
    states = dict.fromkeys(stacks, "ok")
    for error in errors:
        path = str(error.path).replace("\\", "/")
        owner = next((stack for stack in owned if path.startswith(stack + "/")), None)
        if owner is None:
            return dict.fromkeys(stacks, "partial")
        states[owner] = "partial"
    return states


def _source_facts(scope: ReconcileScope, source_root: Path | None) -> SourceFacts:
    """Read the Terraform source once for the run. No source, or a source that fails, gives no declarations."""
    if source_root is None:
        return SourceFacts()
    # Imported here, not at module level: the HCL parser is needed only when a source is read, so the app and the
    # unit tests that import it do not load the parser.
    from app.discovery.terraform_source import discover_terraform_source, read_source_revision

    try:
        discovered = discover_terraform_source(source_root)
    except (ValueError, NotADirectoryError):
        return SourceFacts()  # the stacks stay not_run (D.4 rule 4)
    declarations: list[TerraformDeclaration] = []
    metadata: dict[tuple[str, str], dict[str, str]] = {}
    for resource in discovered.resources:
        resource_type = INVENTORY_TYPE_FOR_RESOURCE.get(resource.resource_type)
        if resource_type is None:
            continue  # a type outside the inventory catalogue is not stored
        declarations.append(
            TerraformDeclaration(
                scope=scope,
                stack=resource.stack,
                resource_type=resource_type,
                name=resource.name,
                address=resource.address,
                identifier=None,  # no verified cloud identifier from source: never a deployed claim
            )
        )
        facts = {"source_file": resource.file, "declared_name": resource.name}
        if resource_type == "security_group":
            users = discovered.security_group_users.get(resource.stack, {}).get(resource.address, ())
            facts.update(_declared_users(users))
        metadata[(resource.stack, resource.address)] = facts
    return SourceFacts(
        declarations=tuple(declarations),
        source_scan=_stack_scan_states(discovered.stacks, discovered.errors),
        revision=read_source_revision(source_root),
        metadata=metadata,
        roots=tuple(discovered.roots),
        read=True,
    )


# D04: the stored list of declared users stays well inside the attributes size limit. The count is always the full one.
DECLARED_USERS_MAX_CHARS: Final = 2000


def _declared_users(users: Sequence[str]) -> dict[str, str]:
    """The Terraform addresses that name a security group directly in its own stack, as stored attributes."""
    kept: list[str] = []
    size = 0
    for user in users:
        size += len(user) + 1
        if size > DECLARED_USERS_MAX_CHARS:
            break
        kept.append(user)
    return {"used_by": ",".join(kept), "used_by_count": str(len(users))}


def declaration_identifier(stack: str, address: str) -> str:
    """The stored key of a Terraform-defined row that has no cloud identifier. A hash of stack and address, so it is
    stable across runs and never looks like a cloud identifier."""
    return "tf-" + hashlib.sha256(f"{stack}\n{address}".encode()).hexdigest()[:40]


def _reconcile_aws(
    scope: ReconcileScope, result: AwsDiscoveryResult, facts: SourceFacts | None = None
) -> Sequence[ReconciledResource]:
    observations = [
        AwsObservation(scope=scope, resource_type=item.resource_type, identifier=item.identifier, name=item.name)
        for item in result.items
    ]
    declarations = facts.declarations if facts is not None else ()
    source_scan = facts.source_scan if facts is not None else {}
    return reconcile(
        scope,
        list(declarations),
        observations,
        AwsScan(scope=scope, states=_scan_states(result)),
        source_scan,
    )


def _load_run(engine: Engine, run_id: uuid.UUID) -> tuple[Row[Any], str | None] | None:
    with engine.connect() as conn:
        run = conn.execute(
            select(
                discovery_runs.c.project_id,
                discovery_runs.c.target_id,
                discovery_runs.c.account_ref,
                discovery_runs.c.region,
                discovery_runs.c.status,
            ).where(discovery_runs.c.id == run_id)
        ).first()
        if run is None:
            return None
        read_role = conn.execute(
            select(aws_accounts.c.read_role_ref)
            .select_from(targets.join(aws_accounts, aws_accounts.c.id == targets.c.aws_account_id))
            .where(targets.c.id == run.target_id)
        ).scalar_one_or_none()
    return run, read_role


def _collect_bounded(collector: Collector, read_role: str | None, region: str, timeout: float) -> AwsDiscoveryResult:
    """Run the collector in a daemon thread and wait at most `timeout` seconds (R1). A call still running after that
    raises TimeoutError; the thread is abandoned (the boto3 client has its own read timeout), so it cannot hold the
    target's lock. A collector exception is re-raised unchanged."""
    outcome: dict[str, Any] = {}

    def work() -> None:
        try:
            outcome["result"] = collector(read_role, region)
        except Exception as exc:  # re-raised in the caller's thread below, with its own type
            outcome["error"] = exc

    worker = threading.Thread(target=work, name="sbe-discovery-collect", daemon=True)
    worker.start()
    worker.join(timeout)
    if worker.is_alive():
        raise TimeoutError("the AWS collector did not finish in time")
    if "error" in outcome:
        raise outcome["error"]
    result: AwsDiscoveryResult = outcome["result"]
    return result


def execute_run(
    engine: Engine,
    run_id: uuid.UUID,
    *,
    collect: Collector | None = None,
    source: SourceResolver | None = None,
    catalog_collect: CatalogCollector | None = None,
    collect_timeout: float = COLLECT_TIMEOUT_SECONDS,
) -> None:
    """Background work for one accepted run. Every failure is recorded as a short code; nothing is logged.

    `source` is an optional override of the Terraform source root (tests pass a fixture root or a resolver that returns
    None). Without it the run reads its own project's source (B6, project_source_root). The run is serialised per
    target (R1), and the collector call is bounded by `collect_timeout`.
    """
    collector = collect or collect_aws
    loaded = _load_run(engine, run_id)
    if loaded is None or loaded[0].status != "running":
        return
    with _target_lock(loaded[0].target_id):
        # Re-read under the lock: the run may have been finished or swept while this one waited for the target.
        current = _load_run(engine, run_id)
        if current is None or current[0].status != "running":
            return
        _execute_locked(engine, run_id, current, collector, source, catalog_collect, collect_timeout)


def _execute_locked(
    engine: Engine,
    run_id: uuid.UUID,
    loaded: tuple[Row[Any], str | None],
    collector: Collector,
    source: SourceResolver | None,
    catalog_collect: CatalogCollector | None,
    collect_timeout: float,
) -> None:
    run, read_role = loaded
    scope = ReconcileScope(
        project_id=str(run.project_id),
        target_id=str(run.target_id),
        account_ref=str(run.account_ref),
        region=str(run.region),
    )
    live_collector = collector
    accepts_scope = False
    try:
        collector_params = inspect.signature(collector).parameters
        accepts_scope = "scope" in collector_params and "bound_scope" in collector_params
    except (TypeError, ValueError):
        accepts_scope = False
    if accepts_scope:
        bound = DiscoveryScope(scope.project_id, scope.target_id, scope.account_ref, scope.region)
        scoped_collect: Any = collector

        def live_collector(role: str | None, region: str) -> AwsDiscoveryResult:
            result: AwsDiscoveryResult = scoped_collect(role, region, scope=bound, bound_scope=bound)
            return result

    result: AwsDiscoveryResult | None = None
    error_code: str | None = None
    try:
        result = _collect_bounded(live_collector, read_role, scope.region, collect_timeout)
    except NotConfiguredError:
        error_code = "NotConfigured"
    except DiscoveryConfigError:
        error_code = "InvalidConfig"
    except TimeoutError:
        error_code = "Timeout"
    except Exception:  # any other failure is recorded by code only, never by message
        error_code = "InternalError"

    try:
        source_root = source() if source is not None else project_source_root(engine, run.project_id)
        facts = _source_facts(scope, source_root)
    except Exception:  # the source failing must not fail the AWS part; the stacks stay not_run
        facts = SourceFacts()
    if result is None:
        _finish(engine, run_id, status="failed", error_code=error_code, items=None, scope=scope)
        return
    rows = _reconcile_aws(scope, result, facts)
    _finish(
        engine,
        run_id,
        status=result.status,
        error_code=result.error_code,
        items=(result, rows),
        scope=scope,
        facts=facts,
    )
    if read_role is not None:
        # GAP-6 rework: the regional instance type catalog rides on the run (at most once per 24 hours per region).
        # It is reference data: its failure is recorded in its own state and never fails the inventory run.
        with contextlib.suppress(Exception):
            refresh_catalog(
                engine,
                scope.region,
                read_role_ref=read_role,
                collect=catalog_collect or collect_catalog,
            )


def _upsert_item(conn: Connection, values: dict[str, Any]) -> None:
    insert_stmt = pg_insert(inventory_items).values(**values)
    conn.execute(
        insert_stmt.on_conflict_do_update(
            constraint="uq_inventory_items_target_identifier",
            set_={
                key: insert_stmt.excluded[key]
                for key in values
                if key not in ("project_id", "target_id", "resource_type", "identifier")
            },
        )
    )


def _touch_unseen_roots(
    conn: Connection, scope: ReconcileScope, run_id: uuid.UUID, facts: SourceFacts, observed_at: datetime
) -> None:
    """Advance observed_at on roots this source read did not see, including when the read found no stacks."""
    seen = [root.stack for root in facts.roots]
    conditions = [
        terraform_roots.c.project_id == uuid.UUID(scope.project_id),
        terraform_roots.c.target_id == uuid.UUID(scope.target_id),
    ]
    if seen:
        conditions.append(terraform_roots.c.stack.notin_(seen))
    conn.execute(
        update(terraform_roots)
        .where(*conditions)
        .values(observed_run_id=run_id, observed_at=observed_at, source_revision=facts.revision)
    )


def _upsert_root(
    conn: Connection, scope: ReconcileScope, run_id: uuid.UUID, root: RootMetadata, values: dict[str, Any]
) -> None:
    """GAP-5: one row per (project, target, root stack). The lock file is stored as present or absent only."""
    row = {
        "project_id": uuid.UUID(scope.project_id),
        "target_id": uuid.UUID(scope.target_id),
        "stack": root.stack,
        "required_version": root.required_version,
        "providers": [{"name": item.name, "version": item.version} for item in root.providers],
        "lock_file_present": root.lock_file_present,
        "source_revision": values["source_revision"],
        "observed_run_id": run_id,
        "observed_at": values["observed_at"],
    }
    insert_stmt = pg_insert(terraform_roots).values(**row)
    conn.execute(
        insert_stmt.on_conflict_do_update(
            constraint="uq_terraform_roots_target_stack",
            set_={key: insert_stmt.excluded[key] for key in row if key not in ("project_id", "target_id", "stack")},
        )
    )


def unseen_aws_rows_to_retire(
    existing: Sequence[tuple[uuid.UUID, str, str]],
    covered_types: frozenset[str],
    seen: set[tuple[str, str]],
) -> list[uuid.UUID]:
    """B7: the ids of stored AWS-only rows (id, resource type, identifier) of a covered type that this run did not see.
    Pure: no database. Rows of other types are left as they are (their scan was not complete)."""
    return [
        row_id
        for row_id, resource_type, identifier in existing
        if resource_type in covered_types and (resource_type, identifier) not in seen
    ]


def _retire_unseen_aws_rows(conn: Connection, scope: ReconcileScope, result: AwsDiscoveryResult) -> None:
    """B7: after a succeeded scan of a type, its AWS-only rows that the run did not see become not_deployed. The row
    keeps its observed_run_id and observed_at (the last run that saw it), so the stale reference stays visible."""
    covered = frozenset(resource_type for resource_type, state in _scan_states(result).items() if state == "succeeded")
    if not covered:
        return
    existing = conn.execute(
        select(inventory_items.c.id, inventory_items.c.resource_type, inventory_items.c.identifier).where(
            inventory_items.c.project_id == uuid.UUID(scope.project_id),
            inventory_items.c.target_id == uuid.UUID(scope.target_id),
            inventory_items.c.stack.is_(None),
            inventory_items.c.resource_type.in_(sorted(covered)),
            inventory_items.c.deployment_status != "not_deployed",
        )
    ).all()
    seen = {(item.resource_type, item.identifier) for item in result.items}
    retire = unseen_aws_rows_to_retire(
        [(row.id, str(row.resource_type), str(row.identifier)) for row in existing], covered, seen
    )
    if retire:
        conn.execute(
            update(inventory_items).where(inventory_items.c.id.in_(retire)).values(deployment_status="not_deployed")
        )


def _finish(
    engine: Engine,
    run_id: uuid.UUID,
    *,
    status: str,
    error_code: str | None,
    items: tuple[AwsDiscoveryResult, Sequence[ReconciledResource]] | None,
    scope: ReconcileScope | None = None,
    facts: SourceFacts | None = None,
) -> None:
    now = datetime.now(UTC)
    with engine.begin() as conn:
        # D04: a run that was already ended (for example swept as Interrupted) must not write late results: its items
        # would replace newer data and its failed status would turn into a success.
        state = conn.execute(
            select(discovery_runs.c.status).where(discovery_runs.c.id == run_id).with_for_update()
        ).scalar_one()
        if state != "running":
            return
        item_count = 0
        if items is not None and scope is not None:
            result, rows = items
            discovered = {(item.resource_type, item.identifier): item for item in result.items}
            for row in rows:
                if row.origin == "terraform":
                    # D.3: a Terraform-defined row. Its key is a hash of stack and address (no cloud identifier yet).
                    stack = row.stack or ""
                    address = row.address or ""
                    meta = facts.metadata.get((stack, address), {}) if facts is not None else {}
                    _upsert_item(
                        conn,
                        {
                            "project_id": uuid.UUID(scope.project_id) if scope is not None else None,
                            "target_id": uuid.UUID(scope.target_id) if scope is not None else None,
                            "account_ref": scope.account_ref if scope is not None else "",
                            "region": scope.region if scope is not None else "",
                            "stack": stack,
                            "terraform_address": address,
                            "resource_type": row.resource_type,
                            "identifier": declaration_identifier(stack, address),
                            "name": meta.get("declared_name"),
                            "source_status": row.source_status,
                            "deployment_status": row.deployment_status,
                            "ownership_status": row.ownership_status,
                            "attributes": dict(meta),
                            "source_revision": facts.revision if facts is not None else None,
                            "observed_run_id": run_id,
                            "observed_at": now,
                        },
                    )
                    item_count += 1
                    continue
                item = discovered[(row.resource_type, row.identifier or "")]
                values = {
                    "project_id": uuid.UUID(scope.project_id),
                    "target_id": uuid.UUID(scope.target_id),
                    "account_ref": scope.account_ref,
                    "region": scope.region,
                    "stack": None,
                    "terraform_address": None,
                    "resource_type": row.resource_type,
                    "identifier": item.identifier,
                    "name": item.name,
                    "source_status": row.source_status,
                    "deployment_status": row.deployment_status,
                    "ownership_status": row.ownership_status,
                    "attributes": dict(item.attributes),
                    "observed_run_id": run_id,
                    "observed_at": now,
                }
                _upsert_item(conn, values)
                item_count += 1
        if items is not None and scope is not None:
            # B7: an AWS-only row that a succeeded scan of its type did not see is no longer deployed.
            _retire_unseen_aws_rows(conn, scope, items[0])
        if items is not None and scope is not None and facts is not None:
            # GAP-5: the root metadata of this run, in the same transaction as the items and the run row.
            root_values = {"source_revision": facts.revision, "observed_at": now}
            for root in facts.roots:
                _upsert_root(conn, scope, run_id, root, root_values)
            # A later source read that no longer saw a stack must still advance that target's source time, so a
            # declaration that left the source is refused as stale_source (S4 / T-D02). Unseen rows are not deleted.
            if facts.read:
                _touch_unseen_roots(conn, scope, run_id, facts, now)
        conn.execute(
            update(discovery_runs)
            .where(discovery_runs.c.id == run_id)
            .values(status=status, error_code=error_code, finished_at=now, item_count=item_count)
        )
        # D.8: tell the project's live dashboards (SSE) that its inventory changed. Same transaction as the run update,
        # so the event exists only when the run row says it finished. The payload holds no AWS values.
        owner = conn.execute(
            select(discovery_runs.c.project_id, targets.c.key)
            .join(targets, targets.c.id == discovery_runs.c.target_id)
            .where(discovery_runs.c.id == run_id)
        ).one()
        # B12: the run's outcome is audited in the same transaction as the run update and the items (no change without a
        # row). Only the short state and code are recorded, never a message or an AWS value.
        audit_detail: dict[str, Any] = {"state": status, "count": item_count}
        if error_code is not None:
            audit_detail["code"] = error_code
        record(
            conn,
            project_id=owner.project_id,
            actor_type="system",
            actor_id="discovery",
            action="discovery.run.finish",
            outcome="error" if status == "failed" else "allowed",
            target_type="target",
            target_id=owner.key,
            detail=audit_detail,
        )
        payload: dict[str, Any] = {
            "target": owner.key,
            "run_id": str(run_id),
            "status": status,
            "item_count": item_count,
        }
        if error_code is not None:
            payload["error_code"] = error_code
        conn.execute(
            insert(platform_events).values(
                project_id=owner.project_id,
                event_type="inventory.updated",
                actor_type="system",
                actor_id="discovery",
                payload=payload,
            )
        )


def slot_number(now: datetime, minutes: int) -> int:
    """The scheduled slot that `now` falls in. Every process computes the same number for the same instant."""
    return int(now.timestamp()) // (minutes * 60)


def start_scheduled_runs(engine: Engine, now: datetime, minutes: int) -> list[uuid.UUID]:
    """D.8: one scheduled run per active target with a read role, per slot. Returns the runs this call created.

    The run's idempotency key is `slot:<target id>:<slot number>` and the table has a unique (project, key) constraint,
    so when two processes race for the same slot exactly one insert succeeds and only that process runs it. minutes 0
    disables the schedule. Targets without a read role are skipped: there is nothing to scan.
    """
    if minutes <= 0:
        return []
    slot = slot_number(now, minutes)
    created: list[uuid.UUID] = []
    with engine.begin() as conn:
        rows = conn.execute(
            select(
                targets.c.id,
                targets.c.project_id,
                targets.c.key,
                targets.c.region_label,
                aws_accounts.c.account_ref,
            )
            .join(
                aws_accounts,
                (aws_accounts.c.id == targets.c.aws_account_id) & (aws_accounts.c.project_id == targets.c.project_id),
            )
            .where(targets.c.status == "active", aws_accounts.c.read_role_ref.is_not(None))
            .order_by(targets.c.project_id, targets.c.key)
        ).all()
        for row in rows:
            run_id = conn.execute(
                pg_insert(discovery_runs)
                .values(
                    project_id=row.project_id,
                    target_id=row.id,
                    account_ref=row.account_ref,
                    region=row.region_label,
                    kind="aws",
                    status="running",
                    idempotency_key=f"{SCHEDULER_KEY_PREFIX}{row.id}:{slot}",
                    requested_by="scheduler",
                )
                .on_conflict_do_nothing(constraint="uq_discovery_runs_project_key")
                .returning(discovery_runs.c.id)
            ).scalar_one_or_none()
            if run_id is None:
                continue  # another process already started this slot for this target
            record(
                conn,
                project_id=row.project_id,
                actor_type="system",
                actor_id="scheduler",
                action="discovery.run.scheduled",
                outcome="allowed",
                target_type="target",
                target_id=row.key,
                detail={"state": "running"},
            )
            created.append(uuid.UUID(str(run_id)))
    return created


def stale_before(now: datetime, minutes: int) -> datetime:
    """The start time before which a run still `running` counts as interrupted (R6). Pure."""
    return now - timedelta(minutes=minutes)


def sweep_stale_runs(engine: Engine, now: datetime, minutes: int = STALE_RUN_MINUTES) -> list[uuid.UUID]:
    """R6: move runs that have been `running` since before `stale_before(now, minutes)` to failed with error_code
    `Interrupted` (the process that held them died). Each move is audited in the same transaction. The update repeats
    the `running` condition, so a run that finishes at the same moment is never overwritten. Returns the swept runs."""
    cutoff = stale_before(now, minutes)
    swept: list[uuid.UUID] = []
    with engine.begin() as conn:
        stale = conn.execute(
            select(discovery_runs.c.id, discovery_runs.c.project_id, targets.c.key)
            .join(targets, targets.c.id == discovery_runs.c.target_id)
            .where(discovery_runs.c.status == "running", discovery_runs.c.started_at < cutoff)
        ).all()
        for row in stale:
            moved = conn.execute(
                update(discovery_runs)
                .where(discovery_runs.c.id == row.id, discovery_runs.c.status == "running")
                .values(status="failed", error_code="Interrupted", finished_at=now)
            ).rowcount
            if moved != 1:
                continue
            record(
                conn,
                project_id=row.project_id,
                actor_type="system",
                actor_id="discovery",
                action="discovery.run.interrupted",
                outcome="error",
                target_type="target",
                target_id=row.key,
                detail={"state": "failed", "code": "Interrupted"},
            )
            swept.append(uuid.UUID(str(row.id)))
    return swept


_RUN_COLUMNS: Final = (
    discovery_runs.c.id,
    discovery_runs.c.kind,
    discovery_runs.c.status,
    discovery_runs.c.error_code,
    discovery_runs.c.item_count,
    discovery_runs.c.started_at,
    discovery_runs.c.finished_at,
    targets.c.key.label("target"),
)


def get_run(conn: Connection, run_id: uuid.UUID) -> Row[Any] | None:
    """One run with its target key. The caller has already checked project membership for the run's project."""
    return conn.execute(
        select(*_RUN_COLUMNS)
        .join(targets, targets.c.id == discovery_runs.c.target_id)
        .where(discovery_runs.c.id == run_id)
    ).first()


def list_runs(conn: Connection, ctx: ProjectContext) -> list[Row[Any]]:
    visible = visible_target_ids(conn, ctx, "read")
    query = (
        select(*_RUN_COLUMNS)
        .join(targets, targets.c.id == discovery_runs.c.target_id)
        .where(discovery_runs.c.project_id == ctx.project_id)
        .order_by(discovery_runs.c.started_at.desc(), discovery_runs.c.id)
    )
    if visible is not None:
        query = query.where(discovery_runs.c.target_id.in_(visible))
    return list(conn.execute(query).all())


def list_items(
    conn: Connection,
    ctx: ProjectContext,
    *,
    target_id: uuid.UUID | None,
    resource_type: str | None,
    source_status: str | None,
    deployment_status: str | None,
    ownership_status: str | None,
) -> list[dict[str, Any]]:
    """Rows of the project's inventory with the effective statuses (DEF-10). The deployment and ownership filters
    compare the effective status, so a filter never reports a status the gate refuses."""
    visible = visible_target_ids(conn, ctx, "read")
    latest = _latest_finished_runs(ctx.project_id)
    query = (
        select(*_ITEM_COLUMNS, latest.c.latest_run_id, latest.c.latest_run_status)
        .join(targets, targets.c.id == inventory_items.c.target_id)
        .outerjoin(discovery_runs, _OBSERVING_RUN)
        .outerjoin(latest, latest.c.target_id == inventory_items.c.target_id)
        .where(inventory_items.c.project_id == ctx.project_id)
        .order_by(targets.c.key, inventory_items.c.resource_type, inventory_items.c.identifier)
    )
    if visible is not None:
        query = query.where(inventory_items.c.target_id.in_(visible))
    if target_id is not None:
        query = query.where(inventory_items.c.target_id == target_id)
    if resource_type is not None:
        query = query.where(inventory_items.c.resource_type == resource_type)
    if source_status is not None:
        query = query.where(inventory_items.c.source_status == source_status)
    items = [_viewed(row) for row in conn.execute(query).all()]
    return [
        item
        for item in items
        if (deployment_status is None or item["deployment_status"] == deployment_status)
        and (ownership_status is None or item["ownership_status"] == ownership_status)
    ]


def get_item(conn: Connection, ctx: ProjectContext, item_id: uuid.UUID) -> dict[str, Any] | None:
    visible = visible_target_ids(conn, ctx, "read")
    latest = _latest_finished_runs(ctx.project_id)
    query = (
        select(*_ITEM_COLUMNS, latest.c.latest_run_id, latest.c.latest_run_status)
        .join(targets, targets.c.id == inventory_items.c.target_id)
        .outerjoin(discovery_runs, _OBSERVING_RUN)
        .outerjoin(latest, latest.c.target_id == inventory_items.c.target_id)
        .where(inventory_items.c.id == item_id, inventory_items.c.project_id == ctx.project_id)
    )
    if visible is not None:
        query = query.where(inventory_items.c.target_id.in_(visible))
    row = conn.execute(query).first()
    return None if row is None else _viewed(row)


# D04: security groups and network items have identifiers that are unique in AWS, so finding one in a request is
# evidence. An instance profile's identifier is a plain name, so it is never matched this way.
_CLOUD_ID_TYPES: Final[frozenset[str]] = frozenset(
    {"vpc", "subnet", "security_group", "route_table", "ami", "instance", "key_pair"}
)
IMPACT_REQUEST_LIMIT: Final = 50


@dataclass(frozen=True)
class ChangeImpact:
    """What the platform knows a change to one item would also touch. Never a claim that nothing else is affected:
    discovery does not collect AWS attachments."""

    item_id: uuid.UUID
    sharing: str  # "shared" with evidence, else "unknown"; there is no "not shared"
    declared_users: list[str] | None  # Terraform addresses in the same stack; None when they were not read
    declared_user_count: int | None  # the full count, also when the list is shortened
    other_targets: list[str]  # other targets of this project, visible to the caller, that list the same item
    open_requests: list[dict[str, str]]
    open_request_count: int


def _mentions(value: Any, identifier: str) -> bool:
    """Whether a configuration value holds this exact identifier (not a longer one that starts with it)."""
    if isinstance(value, str):
        return identifier in re.split(r"[^A-Za-z0-9_-]+", value)
    if isinstance(value, dict):
        return any(_mentions(inner, identifier) for inner in value.values())
    if isinstance(value, list):
        return any(_mentions(inner, identifier) for inner in value)
    return False


def _open_requests_for(
    conn: Connection, ctx: ProjectContext, item: dict[str, Any], visible: set[uuid.UUID] | None
) -> list[dict[str, str]]:
    """Open requests of this project, on targets the caller may read, that reference the item or name its cloud id."""
    referenced = requests.c.id.in_(
        select(request_inventory_refs.c.request_id).where(
            request_inventory_refs.c.project_id == ctx.project_id, request_inventory_refs.c.item_id == item["id"]
        )
    )
    identifier = str(item["identifier"])
    by_identifier = item["stack"] is None and item["resource_type"] in _CLOUD_ID_TYPES
    named = func.strpos(cast(requests.c.configuration, Text), identifier) > 0
    query = (
        select(
            requests.c.code,
            requests.c.operation,
            requests.c.resource_type,
            requests.c.state,
            requests.c.configuration,
            targets.c.key.label("target"),
            referenced.label("referenced"),
        )
        .join(targets, targets.c.id == requests.c.target_id)
        .where(
            requests.c.project_id == ctx.project_id,
            requests.c.state.in_(OPEN_REQUEST_STATES),
            or_(referenced, named) if by_identifier else referenced,
        )
        .order_by(requests.c.created_at.desc(), requests.c.code)
    )
    if visible is not None:
        query = query.where(requests.c.target_id.in_(visible))
    return [
        {
            "code": str(row.code),
            "operation": str(row.operation),
            "resource_type": str(row.resource_type),
            "state": str(row.state),
            "target": str(row.target),
        }
        for row in conn.execute(query).all()
        if row.referenced or _mentions(row.configuration, identifier)
    ]


def change_impact(conn: Connection, ctx: ProjectContext, item_id: uuid.UUID) -> ChangeImpact | None:
    """D04: the change-impact preview of one item. None when the item is not visible to the caller.

    Read only: no AWS call and no write. Everything is limited to this project and to targets the caller may read. A
    match in a hidden target is not reported and not hinted at. Names and tags are never used."""
    item = get_item(conn, ctx, item_id)
    if item is None:
        return None
    visible = visible_target_ids(conn, ctx, "read")
    query = (
        select(targets.c.key)
        .distinct()
        .select_from(inventory_items.join(targets, targets.c.id == inventory_items.c.target_id))
        .where(
            inventory_items.c.project_id == ctx.project_id,
            inventory_items.c.resource_type == item["resource_type"],
            inventory_items.c.identifier == item["identifier"],
            inventory_items.c.id != item["id"],
        )
        .order_by(targets.c.key)
    )
    if visible is not None:
        query = query.where(inventory_items.c.target_id.in_(visible))
    other_targets = [str(key) for key in conn.execute(query).scalars()]
    attributes = item["attributes"] or {}
    users: list[str] | None = None
    user_count: int | None = None
    if item["resource_type"] == "security_group" and "used_by_count" in attributes:
        users = [user for user in str(attributes.get("used_by", "")).split(",") if user]
        user_count = int(attributes["used_by_count"])
    open_requests = _open_requests_for(conn, ctx, item, visible)
    return ChangeImpact(
        item_id=item_id,
        sharing="shared" if other_targets or (user_count or 0) > 1 else "unknown",
        declared_users=users,
        declared_user_count=user_count,
        other_targets=other_targets,
        open_requests=open_requests[:IMPACT_REQUEST_LIMIT],
        open_request_count=len(open_requests),
    )


# D.12: fixed reasons for an item that cannot be imported (the API returns the message with the reason).
IMPORT_REASON_MESSAGES: Final[dict[str, str]] = {
    "already_managed": "this item is already managed by Terraform, so it cannot be imported again",
    "terraform_defined": "this item is defined in the Terraform source; change it with a modify request",
    "ownership_unclear": "the Terraform ownership of this item is not clear, so it cannot be imported yet",
    "source_not_scanned": "the Terraform source of this target has not been scanned, so it cannot be imported yet",
    "ambiguous_identity": "more than one inventory item matches this resource, so it cannot be imported yet",
    "stale_evidence": "the latest refresh did not confirm this item, so it cannot be imported until a refresh does",
}


@dataclass(frozen=True)
class ImportEligibility:
    item_id: uuid.UUID
    status: str  # eligible, locked or unknown
    reason: str | None  # a key of IMPORT_REASON_MESSAGES, None when eligible


def import_eligibility(conn: Connection, ctx: ProjectContext, item_id: uuid.UUID) -> ImportEligibility | None:
    """D.12: whether an inventory item may be imported. None when the item is not visible to the caller.

    Read only: no AWS call and no write. Names and tags are never used. Order of the checks:
    - Terraform-managed items are locked (already_managed), whatever their deployment; Git-defined rows are locked
      (terraform_defined): they change through a modify request;
    - ownership that is not clearly unmanaged is unknown (ownership_unclear); unmanaged items stay import-only;
    - a Terraform source that was not scanned (source_status other than ok) is unknown (source_not_scanned);
    - an item that the target's latest finished observation refresh did not confirm is unknown (stale_evidence, 7.1).
      A NotConfigured run is not that refresh: it never observed AWS, so a previously confirmed item stays eligible;
    - another item of this project, in a target the caller can read, with the same type and identifier is unknown
      (ambiguous_identity). Items in targets the caller cannot read are not counted: they must not be revealed;
    - otherwise the item is eligible. The identifier column is NOT NULL, so every stored item has one.
    """
    item = get_item(conn, ctx, item_id)
    if item is None:
        return None
    if item["ownership_status"] == "managed":
        return ImportEligibility(item_id, "locked", "already_managed")
    if item["stack"] is not None:
        return ImportEligibility(item_id, "locked", "terraform_defined")
    if item["ownership_status"] != "unmanaged":
        return ImportEligibility(item_id, "unknown", "ownership_unclear")
    if item["source_status"] != "ok":
        return ImportEligibility(item_id, "unknown", "source_not_scanned")
    if item["freshness"] == "stale":
        return ImportEligibility(item_id, "unknown", "stale_evidence")
    visible = visible_target_ids(conn, ctx, "read")
    query = (
        select(func.count())
        .select_from(inventory_items)
        .where(
            inventory_items.c.project_id == ctx.project_id,
            inventory_items.c.resource_type == item["resource_type"],
            inventory_items.c.identifier == item["identifier"],
            inventory_items.c.id != item["id"],
        )
    )
    if visible is not None:
        query = query.where(inventory_items.c.target_id.in_(visible))
    matches = conn.execute(query).scalar_one()
    if matches:
        return ImportEligibility(item_id, "unknown", "ambiguous_identity")
    return ImportEligibility(item_id, "eligible", None)


def target_id_for_key(conn: Connection, ctx: ProjectContext, target_key: str) -> uuid.UUID | None:
    value = conn.execute(
        select(targets.c.id).where(targets.c.project_id == ctx.project_id, targets.c.key == target_key)
    ).scalar_one_or_none()
    return uuid.UUID(str(value)) if value is not None else None


def visible_target_id_for_key(conn: Connection, ctx: ProjectContext, target_key: str) -> uuid.UUID | None:
    """The target of this project with this key, when the caller may read it. None otherwise (never a hint)."""
    target_id = target_id_for_key(conn, ctx, target_key)
    if target_id is None:
        return None
    visible = visible_target_ids(conn, ctx, "read")
    if visible is not None and target_id not in visible:
        return None
    return target_id


# D.6: the selector kinds offered to the forms, and the inventory resource type behind each one.
SELECTOR_RESOURCE_TYPES: Final[dict[str, str]] = {
    "ami": "ami",
    "vpc": "vpc",
    "subnet": "subnet",
    "security_group": "security_group",
    "route_table": "route_table",
    "instance_profile": "instance_profile",
}


def selector_options(conn: Connection, ctx: ProjectContext, target_id: uuid.UUID, kind: str) -> list[dict[str, Any]]:
    """Values for a create form. Only items whose effective deployment is `deployed` (DEF-10: the observing run
    succeeded) and whose effective ownership is `managed` or `unmanaged` are offered (D6-2). Unverified, not_deployed,
    pending and unknown items are never offered."""
    rows = conn.execute(
        select(
            inventory_items.c.id,
            inventory_items.c.identifier,
            inventory_items.c.name,
            inventory_items.c.stack,
            inventory_items.c.terraform_address,
            inventory_items.c.source_status,
            inventory_items.c.deployment_status,
            inventory_items.c.ownership_status,
            discovery_runs.c.status.label("run_status"),
        )
        .outerjoin(discovery_runs, _OBSERVING_RUN)
        .where(
            inventory_items.c.project_id == ctx.project_id,
            inventory_items.c.target_id == target_id,
            inventory_items.c.resource_type == SELECTOR_RESOURCE_TYPES[kind],
        )
        .order_by(inventory_items.c.identifier)
    ).all()
    gated = [_gated(row) for row in rows]
    return [
        item
        for item in gated
        if item["deployment_status"] == "deployed" and item["ownership_status"] in ("managed", "unmanaged")
    ]


_ITEM_COLUMNS: Final = (
    inventory_items.c.id,
    targets.c.key.label("target"),
    inventory_items.c.account_ref,
    inventory_items.c.region,
    inventory_items.c.stack,
    inventory_items.c.terraform_address,
    inventory_items.c.resource_type,
    inventory_items.c.identifier,
    inventory_items.c.name,
    inventory_items.c.source_status,
    inventory_items.c.deployment_status,
    inventory_items.c.ownership_status,
    inventory_items.c.attributes,
    inventory_items.c.observed_run_id,
    inventory_items.c.observed_at,
    inventory_items.c.source_revision,
    discovery_runs.c.status.label("run_status"),
)
# DEF-10: the run that observed a row. Its status is the evidence the gate needs (domain.inventory_verification).
_OBSERVING_RUN: Final = and_(
    discovery_runs.c.id == inventory_items.c.observed_run_id,
    discovery_runs.c.project_id == inventory_items.c.project_id,
)


def _gated(row: Row[Any]) -> dict[str, Any]:
    """One stored inventory row as a dict with the effective statuses and their reasons (DEF-10).

    The stored values are never shown. Every read path that returns a deployment or ownership status goes through here,
    so the answer is the same on every path. The row must carry source_status, stack, terraform_address and run_status.
    """
    values = dict(row._mapping)
    values.pop("run_status", None)
    gate = effective_status(
        deployment_status=row.deployment_status,
        ownership_status=row.ownership_status,
        source_status=row.source_status,
        stack=row.stack,
        terraform_address=row.terraform_address,
        run_status=row.run_status,
    )
    values.update(
        deployment_status=gate.deployment_status,
        deployment_reason=gate.deployment_reason,
        ownership_status=gate.ownership_status,
        ownership_reason=gate.ownership_reason,
    )
    return values


def _latest_finished_runs(project_id: uuid.UUID) -> Subquery:
    """The newest finished observation run of each target of the project. A running refresh is not evidence yet.

    A finished run with error_code NotConfigured never observed AWS, so it is not a refresh for freshness: the last
    run that actually attempted observation remains the evidence. A real failed refresh (Timeout, InternalError,
    Interrupted, InvalidConfig, and the like) still becomes the latest run and labels unconfirmed items stale.
    """
    return (
        select(
            discovery_runs.c.target_id,
            discovery_runs.c.id.label("latest_run_id"),
            discovery_runs.c.status.label("latest_run_status"),
        )
        .distinct(discovery_runs.c.target_id)
        .where(
            discovery_runs.c.project_id == project_id,
            discovery_runs.c.finished_at.is_not(None),
            or_(discovery_runs.c.error_code.is_(None), discovery_runs.c.error_code != "NotConfigured"),
        )
        .order_by(discovery_runs.c.target_id, discovery_runs.c.finished_at.desc(), discovery_runs.c.id)
        .subquery("latest_run")
    )


_STALE_REASONS: Final[dict[str, str]] = {
    "failed": "refresh_failed",
    "partial": "refresh_incomplete",
    "succeeded": "not_seen",
}


def item_freshness(observed_run_id: Any, latest_run_id: Any, latest_run_status: str | None) -> tuple[str, str | None]:
    """D04: how the row relates to its target's newest finished refresh. Pure.

    - current: that refresh succeeded and wrote this row;
    - incomplete: that refresh wrote this row but did not finish completely;
    - stale: that refresh did not write this row, so the row is the last good data of an older one. The reason says why
      (refresh_failed, refresh_incomplete, not_seen)."""
    if latest_run_id is None or latest_run_status not in _STALE_REASONS:
        return "stale", "no_finished_refresh"
    if observed_run_id != latest_run_id:
        return "stale", _STALE_REASONS[latest_run_status]
    if latest_run_status == "succeeded":
        return "current", None
    return "incomplete", _STALE_REASONS[latest_run_status]


def _viewed(row: Row[Any]) -> dict[str, Any]:
    """A gated row (DEF-10) with its freshness, for the list and detail reads."""
    values = _gated(row)
    freshness, reason = item_freshness(
        values["observed_run_id"], values.pop("latest_run_id"), values.pop("latest_run_status")
    )
    values.update(freshness=freshness, freshness_reason=reason)
    return values


# D.9: what an AI agent may read through the MCP tool get_aws_inventory. Identifiers, names, types, addresses and the
# three status fields only. Never the attributes (which can hold configuration values), the account reference, the
# region, or the run ids.
AGENT_ITEM_FIELDS: Final = (
    "target",
    "resource_type",
    "identifier",
    "name",
    "stack",
    "terraform_address",
    "source_status",
    "deployment_status",
    "deployment_reason",
    "ownership_status",
    "ownership_reason",
    "observed_at",
)


def read_inventory_for_agent(
    conn: Connection,
    project_id: uuid.UUID,
    target_id: uuid.UUID,
    target_key: str,
    resource_type: str | None,
) -> list[dict[str, Any]]:
    """Sanitized inventory for one target. The caller has checked project scope and that the target is not restricted.
    Writes one `mcp.read` audit row in the same transaction. Only AGENT_ITEM_FIELDS leave this function."""
    query = (
        select(
            inventory_items.c.resource_type,
            inventory_items.c.identifier,
            inventory_items.c.name,
            inventory_items.c.stack,
            inventory_items.c.terraform_address,
            inventory_items.c.source_status,
            inventory_items.c.deployment_status,
            inventory_items.c.ownership_status,
            inventory_items.c.observed_at,
            discovery_runs.c.status.label("run_status"),
        )
        .outerjoin(discovery_runs, _OBSERVING_RUN)
        .where(inventory_items.c.project_id == project_id, inventory_items.c.target_id == target_id)
        .order_by(inventory_items.c.resource_type, inventory_items.c.identifier)
    )
    if resource_type is not None:
        query = query.where(inventory_items.c.resource_type == resource_type)
    items = []
    for row in conn.execute(query).all():
        gated = _gated(row)
        items.append(
            {
                "target": target_key,
                "resource_type": gated["resource_type"],
                "identifier": gated["identifier"],
                "name": gated["name"],
                "stack": gated["stack"],
                "terraform_address": gated["terraform_address"],
                "source_status": gated["source_status"],
                "deployment_status": gated["deployment_status"],
                "deployment_reason": gated["deployment_reason"],
                "ownership_status": gated["ownership_status"],
                "ownership_reason": gated["ownership_reason"],
                "observed_at": gated["observed_at"].isoformat() if gated["observed_at"] is not None else None,
            }
        )
    record(
        conn,
        project_id=project_id,
        actor_type="agent",
        actor_id="mcp",
        action="mcp.read",
        outcome="allowed",
        target_type="target",
        target_id=target_key,
        detail={"permission": "read", "count": len(items)},
    )
    return items


# D.7: a modify request names an existing resource by an inventory item of the same project and target. The request
# keeps the item id and the run that observed it. Only Terraform-managed items can be referenced: a direct modify needs
# a deployed item, a configuration-only change needs a not-deployed item. Unmanaged and unverified items are refused.
INVENTORY_TYPE_FOR_RESOURCE: Final[dict[str, str]] = {
    "aws_vpc": "vpc",
    "aws_subnet": "subnet",
    "aws_security_group": "security_group",
    "aws_route_table": "route_table",
    "aws_instance": "instance",
    "aws_iam_instance_profile": "instance_profile",
}
MODIFY_REFERENCE_MESSAGES: Final[dict[str, str]] = {
    # Foreign-project, other-target and unknown items share one message, so a reference cannot probe other projects.
    "not_found": "the inventory item was not found for this request's target",
    "not_modify": "only a modify request can reference an existing resource",
    "type_mismatch": "the inventory item is not of the request's resource type",
    "not_managed": "the inventory item is not managed by Terraform; bring it under Terraform with the Import workflow",
    "not_verified": "the inventory item is not verified; reference a verified item",
    "no_observed_run": "the inventory item has no observed discovery run; run discovery again before referencing it",
    "already_referenced": "this request already references an inventory item",
    "stale_source": "the latest source read no longer saw this resource; refresh discovery",
    "not_importable": "only an unmanaged item with a clear identity can be imported",
    "invalid_mapping": "the Terraform address does not fit this resource type",
    "address_in_use": "the Terraform address is already declared in this stack",
}


class ModifyReferenceError(ValueError):
    """A refused reference. `code` is one of MODIFY_REFERENCE_MESSAGES; the message never names other data."""

    def __init__(self, code: str) -> None:
        super().__init__(MODIFY_REFERENCE_MESSAGES[code])
        self.code = code


_SOURCE_REVISION_RE: Final = re.compile(r"[0-9a-f]{40}")
# S4 (decisions item 8): deployment states that a verified Git source may still be changed through configuration only.
_CONFIG_ONLY_DEPLOYMENTS: Final = frozenset({"unknown", "not_verified", "not_deployed"})


@dataclass(frozen=True)
class ModifyReference:
    request_id: uuid.UUID
    target_id: uuid.UUID
    item_id: uuid.UUID
    reference_mode: str  # "direct" or "config_only"
    observed_run_id: uuid.UUID | None  # direct only
    repository_ref: str | None = None  # config_only only
    stack: str | None = None
    terraform_address: str | None = None
    source_revision: str | None = None


def _verified_repository(conn: Connection, project_id: uuid.UUID, target_id: Any, stack: str | None) -> str | None:
    """The repository (owner/name) of an active stack of this target whose repository connection is active."""
    if not stack:
        return None
    row = conn.execute(
        select(repository_connections.c.repo_ref)
        .select_from(
            stacks.join(
                repository_connections,
                and_(
                    stacks.c.repository_connection_id == repository_connections.c.id,
                    stacks.c.project_id == repository_connections.c.project_id,
                ),
            )
        )
        .where(
            stacks.c.project_id == project_id,
            stacks.c.target_id == target_id,
            stacks.c.source_dir == stack,
            stacks.c.status == "active",
            repository_connections.c.status == "active",
        )
    ).first()
    return None if row is None else str(row.repo_ref)


@dataclass(frozen=True)
class ResolvedModifyItem:
    """The checked identity of one inventory item for a modify request. Every origin (dashboard, REST, Cursor MCP)
    gets it from resolve_modify_item, so the rules are the same everywhere."""

    item_id: uuid.UUID
    reference_mode: str  # "direct" or "config_only"
    observed_run_id: uuid.UUID | None  # direct only
    repository_ref: str | None  # config_only only
    stack: str | None  # config_only only
    row_address: str | None  # config_only only: stored on the reference row, as before
    source_revision: str | None  # config_only only
    terraform_address: str  # the stored address; a modify's resource_reference is taken from it


def resolve_modify_item(
    conn: Connection, project_id: uuid.UUID, target_id: Any, resource_type: str, item_id: uuid.UUID
) -> ResolvedModifyItem:
    """Check one inventory item for a modify request; return its verified identity or refuse it (ModifyReferenceError).

    Nothing is written. Checks, in order: the item belongs to this project and this target (foreign, other-target and
    unknown items share one not_found); its type matches the resource; ownership and deployment follow the D.7 and S4
    rules (unmanaged is refused in every case); and the item has a stored Terraform address, the only address a modify
    may use. The caller stores the result and derives resource_reference from terraform_address.
    - deployed item: direct modify, needs an observed run (NULL is no_observed_run, 409);
    - configuration-only change (S4 rule, decisions item 8): a Git-defined item whose deployment is unknown,
      not_verified or not_deployed. The source identity must be verified: a complete source scan (source_status ok),
      an active repository connection for an active stack of this target, stack, Terraform address and a 40-hex source
      revision. Otherwise not_verified;
    - any other deployment status (pending) is not_verified.
    """
    item = conn.execute(
        select(
            inventory_items.c.target_id,
            inventory_items.c.resource_type,
            inventory_items.c.deployment_status,
            inventory_items.c.ownership_status,
            inventory_items.c.source_status,
            inventory_items.c.observed_run_id,
            inventory_items.c.stack,
            inventory_items.c.terraform_address,
            inventory_items.c.source_revision,
            inventory_items.c.observed_at,
            discovery_runs.c.status.label("run_status"),
        )
        .select_from(inventory_items.outerjoin(discovery_runs, _OBSERVING_RUN))
        .where(inventory_items.c.id == item_id, inventory_items.c.project_id == project_id)
    ).first()
    if item is None or item.target_id != target_id:
        raise ModifyReferenceError("not_found")
    if INVENTORY_TYPE_FOR_RESOURCE.get(resource_type) != item.resource_type:
        raise ModifyReferenceError("type_mismatch")
    if item.ownership_status == "unmanaged":
        raise ModifyReferenceError("not_managed")
    if item.ownership_status != "managed":
        raise ModifyReferenceError("not_verified")
    # 7.1 stale evidence: a later source read of this target that did not rewrite the row no longer saw its address.
    if item.stack and _source_read_after(conn, project_id, target_id, item.observed_at):
        raise ModifyReferenceError("stale_source")
    if item.deployment_status == "deployed" and item.observed_run_id is None:
        raise ModifyReferenceError("no_observed_run")  # a stored deployed item needs its observing run (409, as before)
    # DEF-10: the gate decides the deployment. A stored deployed value without a succeeded observing run is not_verified
    # here, so the item takes the configuration-only path (which checks the Git source identity), never the direct path.
    # A configuration-only change does not need the AWS run (S4, decisions item 8), so the managed check stays stored.
    gate = effective_status(
        deployment_status=item.deployment_status,
        ownership_status=item.ownership_status,
        source_status=item.source_status,
        stack=item.stack,
        terraform_address=item.terraform_address,
        run_status=item.run_status,
    )
    if gate.deployment_status == "deployed":
        if gate.ownership_status != "managed":  # a direct change needs a verified identity (DEF-10)
            raise ModifyReferenceError("not_verified")
        if item.observed_run_id is None:  # the column is NOT NULL; the check keeps a future gap a 409, not a 500
            raise ModifyReferenceError("no_observed_run")
        if not item.terraform_address:
            raise ModifyReferenceError("not_verified")
        address = str(item.terraform_address)
        return ResolvedModifyItem(
            item_id=item_id,
            reference_mode="direct",
            observed_run_id=uuid.UUID(str(item.observed_run_id)),
            repository_ref=None,
            stack=None,
            row_address=None,
            source_revision=None,
            terraform_address=address,
        )
    if gate.deployment_status in _CONFIG_ONLY_DEPLOYMENTS:
        repository = _verified_repository(conn, project_id, target_id, item.stack)
        revision = item.source_revision
        if (
            item.source_status != "ok"
            or repository is None
            or not item.stack
            or not item.terraform_address
            or not revision
            or _SOURCE_REVISION_RE.fullmatch(revision) is None
        ):
            raise ModifyReferenceError("not_verified")
        address = str(item.terraform_address)
        return ResolvedModifyItem(
            item_id=item_id,
            reference_mode="config_only",
            observed_run_id=None,
            repository_ref=repository,
            stack=str(item.stack),
            row_address=address,
            source_revision=revision,
            terraform_address=address,
        )
    raise ModifyReferenceError("not_verified")


def _source_read_after(conn: Connection, project_id: uuid.UUID, target_id: Any, seen_at: datetime) -> bool:
    """A run writes its items and root rows with one timestamp, so a newer root means the item was not seen again."""
    newest = conn.execute(
        select(func.max(terraform_roots.c.observed_at)).where(
            terraform_roots.c.project_id == project_id, terraform_roots.c.target_id == target_id
        )
    ).scalar_one()
    return newest is not None and newest > seen_at


_ADDRESS_RE: Final = re.compile(r"(aws_[a-z0-9_]+)\.[A-Za-z_][A-Za-z0-9_-]{0,63}")


@dataclass(frozen=True)
class ResolvedImportItem:
    """The checked mapping of one AWS-only item for a controlled import (7.1)."""

    item_id: uuid.UUID
    repository_ref: str
    stack: str
    terraform_address: str
    source_revision: str


def resolve_import_item(
    conn: Connection,
    ctx: ProjectContext,
    target_id: Any,
    resource_type: str,
    item_id: uuid.UUID,
    *,
    stack: str,
    terraform_address: str,
) -> ResolvedImportItem:
    """Check an import item and the caller's explicit mapping (stack and address); nothing is written.

    Names and tags are never used to choose either. The stack must have an active repository connection and a recorded
    40-hex source revision, and the address must not already be declared there (never a duplicate)."""
    eligibility = import_eligibility(conn, ctx, item_id)
    item = get_item(conn, ctx, item_id)
    # get_item has already applied project and target visibility; its view carries no target id.
    item_target = conn.execute(
        select(inventory_items.c.target_id).where(
            inventory_items.c.id == item_id, inventory_items.c.project_id == ctx.project_id
        )
    ).scalar_one_or_none()
    if eligibility is None or item is None or item_target != target_id:
        raise ModifyReferenceError("not_found")
    if INVENTORY_TYPE_FOR_RESOURCE.get(resource_type) != item["resource_type"]:
        raise ModifyReferenceError("type_mismatch")
    if eligibility.status != "eligible":
        raise ModifyReferenceError("not_importable")
    match = _ADDRESS_RE.fullmatch(terraform_address)
    if match is None or match.group(1) != resource_type:
        raise ModifyReferenceError("invalid_mapping")
    repository = _verified_repository(conn, ctx.project_id, target_id, stack)
    revision = conn.execute(
        select(terraform_roots.c.source_revision).where(
            terraform_roots.c.project_id == ctx.project_id,
            terraform_roots.c.target_id == target_id,
            terraform_roots.c.stack == stack,
        )
    ).scalar_one_or_none()
    if repository is None or not revision or _SOURCE_REVISION_RE.fullmatch(revision) is None:
        raise ModifyReferenceError("not_verified")
    declared = conn.execute(
        select(inventory_items.c.id).where(
            inventory_items.c.project_id == ctx.project_id,
            inventory_items.c.target_id == target_id,
            inventory_items.c.stack == stack,
            inventory_items.c.terraform_address == terraform_address,
        )
    ).first()
    if declared is not None:
        raise ModifyReferenceError("address_in_use")
    return ResolvedImportItem(item_id, repository, stack, terraform_address, str(revision))


def record_modify_reference(
    conn: Connection, project_id: uuid.UUID, request_id: uuid.UUID, item_id: uuid.UUID
) -> ModifyReference:
    """Store the reference of a modify request to one inventory item, or refuse it (ModifyReferenceError).

    The caller runs this in the same transaction as the request's creation, so a refused reference leaves no request
    behind. The request must be a modify request of this project with no reference yet; the item is checked by
    resolve_modify_item, the one shared path.
    """
    request = conn.execute(
        select(requests.c.operation, requests.c.target_id, requests.c.resource_type).where(
            requests.c.id == request_id, requests.c.project_id == project_id
        )
    ).first()
    if request is None:
        raise ModifyReferenceError("not_found")
    if request.operation != "modify":
        raise ModifyReferenceError("not_modify")
    if conn.execute(
        select(request_inventory_refs.c.id).where(request_inventory_refs.c.request_id == request_id)
    ).first():
        raise ModifyReferenceError("already_referenced")
    resolved = resolve_modify_item(conn, project_id, request.target_id, request.resource_type, item_id)
    conn.execute(
        insert(request_inventory_refs).values(
            project_id=project_id,
            request_id=request_id,
            target_id=request.target_id,
            item_id=item_id,
            reference_mode=resolved.reference_mode,
            observed_run_id=resolved.observed_run_id,
            repository_ref=resolved.repository_ref,
            stack=resolved.stack,
            terraform_address=resolved.row_address,
            source_revision=resolved.source_revision,
        )
    )
    return ModifyReference(
        request_id=request_id,
        target_id=uuid.UUID(str(request.target_id)),
        item_id=item_id,
        reference_mode=resolved.reference_mode,
        observed_run_id=resolved.observed_run_id,
        repository_ref=resolved.repository_ref,
        stack=resolved.stack,
        terraform_address=resolved.row_address,
        source_revision=resolved.source_revision,
    )


def modify_reference_for_request(conn: Connection, project_id: uuid.UUID, request_id: uuid.UUID) -> Row[Any] | None:
    return conn.execute(
        select(
            request_inventory_refs.c.item_id,
            request_inventory_refs.c.observed_run_id,
            request_inventory_refs.c.target_id,
            request_inventory_refs.c.created_at,
            request_inventory_refs.c.reference_mode,
            request_inventory_refs.c.repository_ref,
            request_inventory_refs.c.stack,
            request_inventory_refs.c.terraform_address,
            request_inventory_refs.c.source_revision,
        ).where(request_inventory_refs.c.request_id == request_id, request_inventory_refs.c.project_id == project_id)
    ).first()
