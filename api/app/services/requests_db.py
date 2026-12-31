"""Persistent requests (B.3, B.5). One request is one transaction: the request, its job, the history event, the
platform event, the idempotency record and the audit row commit together or not at all (database.md section 4).

Rules enforced here:
- Only resource types in the catalog policy (ENABLED, not blocked) can be requested.
- The target must be an active target of the same project (composite foreign key as the last line of defence).
- Idempotency (D-039): the key is scoped to the actor (actor_type, actor_id). Same actor, same key and same input
  returns the same request (200); same actor, same key and different input is 409. Another actor never retrieves
  this request through the key. Whitespace around target_key, resource_type and summary is stripped before hashing.
- An identical open request for the same target is 409 (partial unique index).
- A second open request on the same stack is 409 (F.4). It names the other request code only when that request was
  created by the same actor (D-041); for any other actor the 409 body is the same generic text for every holder.
- Subnet and security-group rules apply to every origin (services/resource_rules.py).
- Configuration may not contain secret-looking names or values, and is capped in size. Secrets are referenced
  by name only, never stored.
- Two origins: the dashboard (a signed-in user) and Cursor (an agent registered in the project).
- When the project target has exactly one active stack, create stores that stack_id. Replay does not rewrite it.
"""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from fastapi import HTTPException
from sqlalchemy import Connection, insert, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError

from app.auth.identity import Identity
from app.db.schema import (
    OPEN_REQUEST_STATES,
    agent_sessions,
    agents,
    idempotency_records,
    jobs,
    leases,
    platform_events,
    request_events,
    requests,
    stacks,
    targets,
)
from app.discovery.config import has_account_id
from app.domain.secret_check import contains_secret
from app.registry.catalog_policy import BLOCKED_PREFIXES, ENABLED
from app.services.audit import record
from app.services.inventory import record_modify_reference, resolve_modify_item
from app.services.resource_rules import check_resource_rules
from app.services.stack_conflict import STACK_CONFLICT, lock_stack

SCOPE = "request.create"
MAX_CONFIG_BYTES = 16384
# D-041: the 409 for an actor who did not create the holding request. The same text for every holder, so the body never
# carries the holder's code, state, summary or origin. It keeps the F.4 prefix (the same status and error text).
STACK_CONFLICT_HELD_BY_OTHER = f"{STACK_CONFLICT} held by another actor"
__all__ = ["Actor", "contains_secret", "create_request", "cursor_actor", "dashboard_actor", "input_hash"]


@dataclass(frozen=True)
class Actor:
    """Who creates a request. origin is the channel; actor_type and actor_id say who acted in it."""

    origin: str  # "dashboard" or "cursor"
    actor_type: str  # "user" or "agent"
    actor_id: str  # login for a user, agent name for an agent
    user_id: uuid.UUID | None = None
    agent_id: uuid.UUID | None = None


def dashboard_actor(identity: Identity) -> Actor:
    return Actor(origin="dashboard", actor_type="user", actor_id=identity.login, user_id=identity.user_id)


def ensure_agent(conn: Connection, project_id: uuid.UUID, name: str) -> uuid.UUID:
    """Register an agent name in the project (idempotent). Enrollment and tokens are Stage E."""
    conn.execute(
        pg_insert(agents)
        .values(project_id=project_id, name=name, principal_ref="mcp-cursor")
        .on_conflict_do_nothing(index_elements=["project_id", "name"])
    )
    return uuid.UUID(
        str(
            conn.execute(
                select(agents.c.id).where(agents.c.project_id == project_id, agents.c.name == name)
            ).scalar_one()
        )
    )


def cursor_actor(conn: Connection, project_id: uuid.UUID, name: str) -> Actor:
    agent_id = ensure_agent(conn, project_id, name)
    return Actor(origin="cursor", actor_type="agent", actor_id=name, agent_id=agent_id)


def canonical(payload: Any) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)


def input_hash(payload: Any) -> str:
    return hashlib.sha256(canonical(payload).encode()).hexdigest()


def contains_account_id(value: Any) -> bool:
    """True when a 12-digit AWS account ID appears in any string of value: a mapping key, a string value, or any
    string nested in a mapping or a list (M3). Only the boolean leaves this function; the value is never echoed."""
    if isinstance(value, dict):
        return any(contains_account_id(key) or contains_account_id(item) for key, item in value.items())
    if isinstance(value, list | tuple):
        return any(contains_account_id(item) for item in value)
    if isinstance(value, str):
        return has_account_id(value)
    return False


ACCOUNT_ID_REFUSAL = "an AWS account ID is not allowed in a request; use a reference name instead"


def check_account_ids(*fields: Any) -> None:
    """Refuse a request whose fields carry an AWS account ID anywhere (M3, D1-1). Every field of a request is passed
    here: target key, resource type, summary and configuration, nested values included."""
    if any(contains_account_id(field) for field in fields):
        raise HTTPException(status_code=400, detail=ACCOUNT_ID_REFUSAL)


def check_summary(summary: str) -> None:
    """A summary is shown to the agent and the dashboard, so it gets the secret rule as well."""
    if contains_secret(summary):
        raise HTTPException(status_code=400, detail="summary contains a secret-looking value")


def check_configuration(configuration: dict[str, Any]) -> None:
    if len(canonical(configuration).encode()) > MAX_CONFIG_BYTES:
        raise HTTPException(status_code=400, detail="configuration is too large")
    if contains_secret(configuration):
        raise HTTPException(
            status_code=400,
            detail="configuration contains a secret-looking name or value; reference a secret by name instead",
        )


def check_resource_type(resource_type: str) -> None:
    if resource_type not in ENABLED or resource_type.startswith(BLOCKED_PREFIXES):
        raise HTTPException(status_code=400, detail="resource type is not available in the catalog")


REFERENCE_KEY = "resource_reference"
REFERENCE_NAME = r"[A-Za-z_][A-Za-z0-9_-]{0,62}"


# The message for a modify that names no inventory item (D.7). It names resource_reference too, because that value is
# taken from the item, so a caller who sends only a typed reference is told where it comes from.
MODIFY_NEEDS_ITEM = (
    "a modify request must reference an inventory item of this target (existing_item_id); "
    "its resource_reference is taken from that item"
)


def _check_typed_reference(resource_type: str, configuration: dict[str, Any]) -> None:
    """Without an inventory item, a supplied resource_reference must at least look like <resource_type>.<name>.
    A typed reference alone never makes a modify; this check only gives a malformed value its own message."""
    reference = configuration.get(REFERENCE_KEY)
    if reference is None:
        return
    if (
        not isinstance(reference, str)
        or re.fullmatch(re.escape(resource_type) + r"\." + REFERENCE_NAME, reference) is None
    ):
        raise HTTPException(status_code=400, detail=f"{REFERENCE_KEY} must look like {resource_type}.<name>")


def _modify_configuration(
    conn: Connection,
    project_id: uuid.UUID,
    target_uuid: uuid.UUID,
    resource_type: str,
    configuration: dict[str, Any],
    item_id: uuid.UUID,
) -> dict[str, Any]:
    """The canonical configuration of a modify that names an inventory item. This is the one validation path for
    the dashboard, the REST API and Cursor MCP.

    The item is checked first (resolve_modify_item: membership, target, type, ownership, deployment and source identity,
    as the D.7 and S4 rules). Only then is resource_reference taken from the item's stored Terraform address. A
    caller's resource_reference is accepted only when it equals that address exactly; otherwise nothing is persisted.
    """
    resolved = resolve_modify_item(conn, project_id, target_uuid, resource_type, item_id)
    supplied = configuration.get(REFERENCE_KEY)
    if supplied is not None and supplied != resolved.terraform_address:
        raise HTTPException(
            status_code=400, detail=f"{REFERENCE_KEY} does not match the inventory item's Terraform address"
        )
    canonical = dict(configuration)
    canonical[REFERENCE_KEY] = resolved.terraform_address
    canonical["reference_verified"] = True  # the address comes from a verified inventory item
    return canonical


def _sqlstate(exc: BaseException) -> str | None:
    return getattr(getattr(exc, "orig", None), "sqlstate", None)


def _matching_active_stack_id(conn: Connection, project_id: uuid.UUID, target_id: uuid.UUID) -> uuid.UUID | None:
    """The target's only active stack, or None when there is none or more than one."""
    found = list(
        conn.execute(
            select(stacks.c.id).where(
                stacks.c.project_id == project_id,
                stacks.c.target_id == target_id,
                stacks.c.status == "active",
            )
        ).scalars()
    )
    if len(found) != 1:
        return None
    return uuid.UUID(str(found[0]))


def target_id_for(conn: Connection, project_id: uuid.UUID, target_key: str) -> uuid.UUID:
    row = conn.execute(
        select(targets.c.id).where(
            targets.c.project_id == project_id, targets.c.key == target_key, targets.c.status == "active"
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=400, detail="unknown target")
    return uuid.UUID(str(row.id))


def scoped_idempotency_key(actor: Actor, client_key: str) -> str:
    """The stored key of a client key, scoped to the actor (D-039). Two actors who send the same client key never
    share a record. The actor type and id contain no colon (login and agent name patterns), so the input is
    unambiguous. Always 64 hex characters, inside the 128-character limit."""
    return hashlib.sha256(f"{actor.actor_type}:{actor.actor_id}:{client_key}".encode()).hexdigest()


def _stored_idempotency(conn: Connection, project_id: uuid.UUID, idempotency_key: str) -> Any:
    return conn.execute(
        select(idempotency_records.c.request_hash, idempotency_records.c.result_request_id).where(
            idempotency_records.c.project_id == project_id,
            idempotency_records.c.scope == SCOPE,
            idempotency_records.c.key == idempotency_key,
        )
    ).first()


def _replay_or_refuse(conn: Connection, existing: Any, digest: str) -> tuple[uuid.UUID, str, bool]:
    """A stored idempotency record: the same input replays its request (created False), other input is refused."""
    if existing.request_hash != digest:
        raise HTTPException(status_code=409, detail="idempotency key was already used with different input")
    code = conn.execute(select(requests.c.code).where(requests.c.id == existing.result_request_id)).scalar_one()
    return existing.result_request_id, code, False


@dataclass(frozen=True)
class _StackHolder:
    """The open request that holds a stack, with the identity that created it (D-041)."""

    code: str
    created_by_user_id: uuid.UUID | None
    created_by_agent_id: uuid.UUID | None


def _stack_holder(conn: Connection, project_id: uuid.UUID, stack_id: uuid.UUID) -> _StackHolder | None:
    row = conn.execute(
        select(requests.c.code, requests.c.created_by_user_id, requests.c.created_by_agent_id)
        .where(
            requests.c.project_id == project_id,
            requests.c.stack_id == stack_id,
            requests.c.state.in_(OPEN_REQUEST_STATES),
        )
        .order_by(requests.c.created_at, requests.c.code)
        .limit(1)
    ).first()
    if row is None:
        return None
    return _StackHolder(
        code=row.code, created_by_user_id=row.created_by_user_id, created_by_agent_id=row.created_by_agent_id
    )


def _created_by_same_actor(holder: _StackHolder, actor: Actor) -> bool:
    """D-041: the holder is the same actor when this actor_type created it. A user is identified by user_id (its login),
    an agent by agent_id (its name). Another actor type never matches."""
    if actor.actor_type == "user":
        return actor.user_id is not None and holder.created_by_user_id == actor.user_id
    if actor.actor_type == "agent":
        return actor.agent_id is not None and holder.created_by_agent_id == actor.agent_id
    return False


def _refuse_stack_conflict(holder: _StackHolder, actor: Actor) -> None:
    """D-041: the same actor is told which request holds the stack (C02 shows it). Any other actor gets the generic 409,
    byte-identical for every holder, so no code, state, summary or origin of another actor's request is disclosed."""
    if _created_by_same_actor(holder, actor):
        raise HTTPException(status_code=409, detail=f"{STACK_CONFLICT} {holder.code}")
    raise HTTPException(status_code=409, detail=STACK_CONFLICT_HELD_BY_OTHER)


def create_request(
    conn: Connection,
    *,
    project_id: uuid.UUID,
    actor: Actor,
    idempotency_key: str,
    target_key: str,
    operation: str,
    resource_type: str,
    summary: str,
    configuration: dict[str, Any],
    existing_item_id: uuid.UUID | None = None,
) -> tuple[uuid.UUID, str, bool]:
    """Returns (request id, request code, created). created is False for an idempotent replay.

    existing_item_id (D.7) names an inventory item of this project and target for a modify request. It is stored in
    the same transaction as the request; a refused reference raises ModifyReferenceError and nothing is written.
    idempotency_key is the client key. Only its actor-scoped form (D-039) is looked up and stored.
    """
    # D-039: surrounding whitespace is not part of the request. Stripped before the hash and the insert (new requests).
    target_key = target_key.strip()
    resource_type = resource_type.strip()
    summary = summary.strip()
    record_key = scoped_idempotency_key(actor, idempotency_key)
    check_account_ids(target_key, resource_type, summary, configuration)
    check_summary(summary)
    check_resource_type(resource_type)
    check_configuration(configuration)
    if operation == "create" and REFERENCE_KEY in configuration:
        raise HTTPException(status_code=400, detail="resource_reference is only used for modify requests")
    if existing_item_id is not None and operation != "modify":
        raise HTTPException(status_code=400, detail="only a modify request can reference an inventory item")
    if operation == "modify" and existing_item_id is None:
        # D7-1: a typed resource_reference alone is never enough. The modify must name an inventory item of this
        # project and target. Nothing is persisted and no job is created.
        _check_typed_reference(resource_type, configuration)
        raise HTTPException(status_code=400, detail=MODIFY_NEEDS_ITEM)
    target_uuid = target_id_for(conn, project_id, target_key)
    if existing_item_id is not None:
        # The item is checked and resource_reference is derived before the idempotency hash, so the hash and the stored
        # request both use the canonical identity, whatever the caller typed.
        configuration = _modify_configuration(
            conn, project_id, target_uuid, resource_type, configuration, existing_item_id
        )

    payload: dict[str, Any] = {
        "target": target_key,
        "operation": operation,
        "resource_type": resource_type,
        "summary": summary,
        "configuration": configuration,
    }
    if existing_item_id is not None:  # added only when given, so earlier idempotency hashes stay the same
        payload["existing_item_id"] = str(existing_item_id)
    digest = input_hash(payload)
    existing = _stored_idempotency(conn, project_id, record_key)
    if existing is not None:
        return _replay_or_refuse(conn, existing, digest)
    # Master 13.2 and 17.1: the same resource rules for every origin, before anything is written. After the replay
    # lookup, so a stored request is still replayed when the inventory has changed since.
    check_resource_rules(
        conn,
        project_id=project_id,
        target_id=target_uuid,
        target_key=target_key,
        operation=operation,
        resource_type=resource_type,
        configuration=configuration,
    )

    stack_id = _matching_active_stack_id(conn, project_id, target_uuid)
    if stack_id is not None:
        lock_stack(conn, stack_id)
        holder = _stack_holder(conn, project_id, stack_id)
        if holder is not None:
            # A concurrent create with the same key may have committed while this one waited for the stack lock.
            winner = _stored_idempotency(conn, project_id, record_key)
            if winner is not None:
                return _replay_or_refuse(conn, winner, digest)
            _refuse_stack_conflict(holder, actor)

    code = f"req-{uuid.uuid4().hex[:8]}"
    try:
        with conn.begin_nested():
            request_id = conn.execute(
                insert(requests)
                .values(
                    code=code,
                    project_id=project_id,
                    target_id=target_uuid,
                    origin=actor.origin,
                    execution_mode="manual_ide",
                    operation=operation,
                    resource_type=resource_type,
                    summary=summary,
                    configuration=configuration,
                    state="Pending",
                    idempotency_key=record_key,
                    input_hash=digest,
                    stack_id=stack_id,
                    created_by_user_id=actor.user_id,
                    created_by_agent_id=actor.agent_id,
                )
                .returning(requests.c.id)
            ).scalar_one()
    except IntegrityError as exc:
        if _sqlstate(exc) == "23505":
            # B4: a concurrent create with the same key won the unique index. The insert waited for that transaction,
            # so its idempotency record is committed now. Replay it (200) instead of reporting a conflict (409).
            winner = _stored_idempotency(conn, project_id, record_key)
            if winner is not None:
                return _replay_or_refuse(conn, winner, digest)
            raise HTTPException(status_code=409, detail="an identical request is already open for this target") from exc
        raise

    if existing_item_id is not None:
        record_modify_reference(conn, project_id, request_id, existing_item_id)
    conn.execute(
        insert(jobs).values(project_id=project_id, request_id=request_id, execution_mode="manual_ide", status="queued")
    )
    conn.execute(
        insert(request_events).values(
            project_id=project_id,
            request_id=request_id,
            from_state=None,
            to_state="Pending",
            actor_type=actor.actor_type,
            actor_id=actor.actor_id[:128],
            execution_mode="manual_ide",
            reason=f"created from {actor.origin}",
        )
    )
    for event_type in ("request.created", "job.created"):
        conn.execute(
            insert(platform_events).values(
                project_id=project_id,
                event_type=event_type,
                request_id=request_id,
                actor_type=actor.actor_type,
                actor_id=actor.actor_id[:128],
                payload={"origin": actor.origin, "state": "Pending"},
            )
        )
    conn.execute(
        insert(idempotency_records).values(
            project_id=project_id, scope=SCOPE, key=record_key, request_hash=digest, result_request_id=request_id
        )
    )
    record(
        conn,
        project_id=project_id,
        actor_type=actor.actor_type,
        actor_id=actor.actor_id,
        action="request.create",
        outcome="allowed",
        target_type="request",
        target_id=code,
        request_id=request_id,
        detail={"origin": actor.origin, "state": "Pending"},
    )
    return request_id, code, True


def list_requests(
    conn: Connection,
    project_id: uuid.UUID,
    visible_targets: set[uuid.UUID] | None = None,
    *,
    state: str | None = None,
    offset: int = 0,
    limit: int = 200,
) -> list[dict[str, Any]]:
    """visible_targets None means every target of the project. Otherwise only requests on those targets.
    state filters by one state. offset and limit make server-side pages (C4-3)."""
    query = (
        select(
            requests.c.code,
            requests.c.state,
            requests.c.origin,
            requests.c.operation,
            requests.c.resource_type,
            requests.c.summary,
            requests.c.created_at,
            targets.c.key.label("target_key"),
            requests.c.target_id,
        )
        .join(targets, targets.c.id == requests.c.target_id)
        .where(requests.c.project_id == project_id)
        .order_by(requests.c.created_at.desc(), requests.c.code.desc())
        .offset(offset)
        .limit(limit)
    )
    if state is not None:
        query = query.where(requests.c.state == state)
    if visible_targets is not None:
        query = query.where(requests.c.target_id.in_(list(visible_targets) or [uuid.UUID(int=0)]))
    return [_row_dict(row) for row in conn.execute(query).all()]


def get_request(
    conn: Connection,
    project_id: uuid.UUID,
    code: str,
    visible_targets: set[uuid.UUID] | None = None,
) -> dict[str, Any]:
    query = (
        select(
            requests.c.id,
            requests.c.code,
            requests.c.state,
            requests.c.origin,
            requests.c.operation,
            requests.c.resource_type,
            requests.c.summary,
            requests.c.created_at,
            targets.c.key.label("target_key"),
            requests.c.target_id,
            requests.c.configuration,
        )
        .join(targets, targets.c.id == requests.c.target_id)
        .where(requests.c.project_id == project_id, requests.c.code == code)
    )
    row = conn.execute(query).first()
    # A request on a target the caller may not see is reported as not found (no existence leak).
    if row is None or (visible_targets is not None and row.target_id not in visible_targets):
        raise HTTPException(status_code=404, detail="not found")
    history = conn.execute(
        select(
            request_events.c.from_state,
            request_events.c.to_state,
            request_events.c.actor_type,
            request_events.c.actor_id,
            request_events.c.reason,
            request_events.c.created_at,
        )
        .where(request_events.c.request_id == row.id, request_events.c.project_id == project_id)
        .order_by(request_events.c.id)
    ).all()
    detail = _row_dict(row)
    detail.pop("id", None)
    detail.pop("target_id", None)
    # The agent that holds the active lease, by name only. The lease token is never read or returned.
    detail["lease_holder"] = conn.execute(
        select(agents.c.name)
        .select_from(leases)
        .join(agent_sessions, agent_sessions.c.id == leases.c.agent_session_id)
        .join(agents, agents.c.id == agent_sessions.c.agent_id)
        .where(leases.c.request_id == row.id, leases.c.released_at.is_(None))
    ).scalar_one_or_none()
    # The claimed workspace folder is named after the request code (workspace.path_for). Only while a claim holds it.
    detail["workspace"] = row.code if detail.get("state") == "Claimed" and detail["lease_holder"] else None
    detail["history"] = [
        {
            "from_state": event.from_state,
            "to_state": event.to_state,
            "actor_type": event.actor_type,
            "actor_id": event.actor_id,
            "reason": event.reason,
            "at": _iso(event.created_at),
        }
        for event in history
    ]
    return detail


def _iso(value: datetime) -> str:
    return value.isoformat()


def _row_dict(row: Any) -> dict[str, Any]:
    data = dict(row._mapping)
    if "created_at" in data:
        data["created_at"] = _iso(data["created_at"])
    data.pop("target_id", None)
    return data
