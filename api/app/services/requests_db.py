"""Persistent dashboard requests (B.3).

One request is one transaction: the request, its job, the history event, the platform event, the idempotency
record and the audit row commit together or not at all (database.md section 4).

Rules enforced here:
- Only resource types in the catalog policy (ENABLED, not blocked) can be requested.
- The target must be an active target of the same project (composite foreign key as the last line of defence).
- Idempotency: same key and same input returns the same request (200); same key with different input is 409.
- An identical open request for the same target is 409 (partial unique index).
- Configuration may not contain secret-looking names or values, and is capped in size. Secrets are referenced
  by name only, never stored.
"""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import datetime
from typing import Any

from fastapi import HTTPException
from sqlalchemy import Connection, insert, select
from sqlalchemy.exc import IntegrityError

from app.auth.identity import Identity
from app.db.schema import idempotency_records, jobs, platform_events, request_events, requests, targets
from app.registry.catalog_policy import BLOCKED_PREFIXES, ENABLED
from app.services.audit import record

SCOPE = "request.create"
MAX_CONFIG_BYTES = 16384
SECRET_NAME = re.compile(r"secret|token|passw|credential|access[_-]?key|private[_-]?key", re.IGNORECASE)
SECRET_VALUE = re.compile(r"AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----")


def canonical(payload: Any) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)


def input_hash(payload: Any) -> str:
    return hashlib.sha256(canonical(payload).encode()).hexdigest()


def contains_secret(value: Any) -> bool:
    if isinstance(value, dict):
        return any(
            (isinstance(key, str) and SECRET_NAME.search(key) is not None) or contains_secret(item)
            for key, item in value.items()
        )
    if isinstance(value, list):
        return any(contains_secret(item) for item in value)
    if isinstance(value, str):
        return SECRET_VALUE.search(value) is not None
    return False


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


def _sqlstate(exc: BaseException) -> str | None:
    return getattr(getattr(exc, "orig", None), "sqlstate", None)


def create_request(
    conn: Connection,
    *,
    project_id: uuid.UUID,
    identity: Identity,
    idempotency_key: str,
    target_key: str,
    operation: str,
    resource_type: str,
    summary: str,
    configuration: dict[str, Any],
) -> tuple[uuid.UUID, str, bool]:
    """Returns (request id, request code, created). created is False for an idempotent replay."""
    check_resource_type(resource_type)
    check_configuration(configuration)
    target = conn.execute(
        select(targets.c.id).where(
            targets.c.project_id == project_id, targets.c.key == target_key, targets.c.status == "active"
        )
    ).first()
    if target is None:
        raise HTTPException(status_code=400, detail="unknown target")

    payload = {
        "target": target_key,
        "operation": operation,
        "resource_type": resource_type,
        "summary": summary,
        "configuration": configuration,
    }
    digest = input_hash(payload)
    existing = conn.execute(
        select(idempotency_records.c.request_hash, idempotency_records.c.result_request_id).where(
            idempotency_records.c.project_id == project_id,
            idempotency_records.c.scope == SCOPE,
            idempotency_records.c.key == idempotency_key,
        )
    ).first()
    if existing is not None:
        if existing.request_hash != digest:
            raise HTTPException(status_code=409, detail="idempotency key was already used with different input")
        code = conn.execute(select(requests.c.code).where(requests.c.id == existing.result_request_id)).scalar_one()
        return existing.result_request_id, code, False

    code = f"req-{uuid.uuid4().hex[:8]}"
    try:
        with conn.begin_nested():
            request_id = conn.execute(
                insert(requests)
                .values(
                    code=code,
                    project_id=project_id,
                    target_id=target.id,
                    origin="dashboard",
                    execution_mode="manual_ide",
                    operation=operation,
                    resource_type=resource_type,
                    summary=summary,
                    configuration=configuration,
                    state="Pending",
                    idempotency_key=idempotency_key,
                    input_hash=digest,
                    created_by_user_id=identity.user_id,
                )
                .returning(requests.c.id)
            ).scalar_one()
    except IntegrityError as exc:
        if _sqlstate(exc) == "23505":
            raise HTTPException(status_code=409, detail="an identical request is already open for this target") from exc
        raise

    conn.execute(
        insert(jobs).values(project_id=project_id, request_id=request_id, execution_mode="manual_ide", status="queued")
    )
    conn.execute(
        insert(request_events).values(
            project_id=project_id,
            request_id=request_id,
            from_state=None,
            to_state="Pending",
            actor_type="user",
            actor_id=identity.login,
            execution_mode="manual_ide",
            reason="created from dashboard",
        )
    )
    for event_type in ("request.created", "job.created"):
        conn.execute(
            insert(platform_events).values(
                project_id=project_id,
                event_type=event_type,
                request_id=request_id,
                actor_type="user",
                actor_id=identity.login,
                payload={"origin": "dashboard", "state": "Pending"},
            )
        )
    conn.execute(
        insert(idempotency_records).values(
            project_id=project_id, scope=SCOPE, key=idempotency_key, request_hash=digest, result_request_id=request_id
        )
    )
    record(
        conn,
        project_id=project_id,
        actor_type="user",
        actor_id=identity.login,
        action="request.create",
        outcome="allowed",
        target_type="request",
        target_id=code,
        request_id=request_id,
        detail={"origin": "dashboard", "state": "Pending"},
    )
    return request_id, code, True


def list_requests(conn: Connection, project_id: uuid.UUID) -> list[dict[str, Any]]:
    rows = conn.execute(
        select(
            requests.c.code,
            requests.c.state,
            requests.c.origin,
            requests.c.operation,
            requests.c.resource_type,
            requests.c.summary,
            requests.c.created_at,
            targets.c.key.label("target_key"),
        )
        .join(targets, targets.c.id == requests.c.target_id)
        .where(requests.c.project_id == project_id)
        .order_by(requests.c.created_at.desc())
        .limit(200)
    ).all()
    return [_row_dict(row) for row in rows]


def get_request(conn: Connection, project_id: uuid.UUID, code: str) -> dict[str, Any]:
    row = conn.execute(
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
        )
        .join(targets, targets.c.id == requests.c.target_id)
        .where(requests.c.project_id == project_id, requests.c.code == code)
    ).first()
    if row is None:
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
    return data
