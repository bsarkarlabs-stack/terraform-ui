"""Request store interface and the in-memory implementation (test loop step 2).

The rest of the code talks only to `RequestStore`. The Postgres implementation replaces
`InMemoryRequestStore` when the database tables (D3) are approved. Until then, requests are
lost on restart, which is accepted for the laptop test loop.

Records hold no secrets. The lease keeps only the token's digest (see app/domain/leases.py).
"""

from __future__ import annotations

import hmac
import threading
from collections.abc import Iterable
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any, Protocol

from app.domain.leases import Lease, LeaseError
from app.domain.request_state import RequestState


@dataclass(frozen=True)
class RequestRecord:
    id: str
    project_id: str
    target_id: str
    summary: str
    state: RequestState
    configuration: dict[str, str]
    lease: Lease | None = None
    workspace: str | None = None  # folder name under the work dir, e.g. "req-0101"
    diff_ref: str | None = None  # file name under the diffs folder, set by submit_code_diff
    changed_files: tuple[str, ...] = ()
    diff_sha256: str | None = None  # SHA-256 of the stored patch (B.4 code revision record)
    version: int = 0  # state version read with the record; put() checks it (compare and set)
    attempts: int = 0  # claims made so far (job attempts); bounded by SBE_MAX_ATTEMPTS (B.6)

    def with_changes(self, **changes: object) -> RequestRecord:
        return replace(self, **changes)  # type: ignore[arg-type]


class StoreConflict(RuntimeError):
    """The stored record changed since it was read. The caller must read it again and retry."""


class RequestStore(Protocol):
    def list_all(self) -> list[RequestRecord]: ...

    def get(self, request_id: str) -> RequestRecord | None: ...

    def put(self, record: RequestRecord) -> RequestRecord:
        """Save the record if its version still matches the stored one. Returns the saved record.

        The store writes the audit row for every state change in the same transaction (B.8)."""
        ...

    def append_event(
        self, request_id: str, event_type: str, actor_id: str, payload: dict[str, Any], token_digest: str
    ) -> None:
        """Record a non-state event such as progress (B.5). Fenced (B1): refused with LeaseError unless token_digest
        is the digest of the request's active lease, checked in the same transaction as the write."""
        ...

    def touch_session(self, request_id: str, token_digest: str) -> None:
        """Record a heartbeat for the agent session of the active claim (B.5, B.6). Fenced like append_event (B1)."""
        ...

    def lock_request(self, request_id: str) -> AbstractContextManager[None]:
        """Hold the request's write lock for the block (B3 cross-process). A claim takes the same lock to commit a
        lease, so no lease can commit while the block runs."""
        ...

    def mark_lost_sessions(self, cutoff: datetime) -> int:
        """Mark sessions with an active claim and no heartbeat since cutoff as lost. Returns how many."""
        ...

    def agent_revoked(self, project_slug: str, holder: str) -> bool:
        """True when the agent named holder in the project has closed sessions and no open session (revoked)."""
        ...


def _is_submission(record: RequestRecord) -> bool:
    """A coding submit: CodeReady with a persisted patch while the lease is still held."""
    return (
        record.state == RequestState.CODE_READY
        and record.lease is not None
        and record.diff_sha256 is not None
        and record.diff_ref is not None
    )


class InMemoryRequestStore:
    """Development and test store only. Allowed only with SBE_STORE=memory in local or test (see config)."""

    def __init__(self, records: Iterable[RequestRecord] = ()) -> None:
        self._lock = threading.Lock()
        self._items: dict[str, RequestRecord] = {}
        self.events: list[tuple[str, str, str, dict[str, Any]]] = []
        for record in records:
            self._items[record.id] = record

    def list_all(self) -> list[RequestRecord]:
        with self._lock:
            return sorted(self._items.values(), key=lambda r: r.id)

    def get(self, request_id: str) -> RequestRecord | None:
        with self._lock:
            return self._items.get(request_id)

    def put(self, record: RequestRecord) -> RequestRecord:
        with self._lock:
            current = self._items.get(record.id)
            if current is not None and current.version != record.version:
                raise StoreConflict(f"{record.id} changed while it was being updated")
            if _is_submission(record) and record.lease is not None:
                # Same rule as the PostgreSQL store (LEASE-1): a coding submit closes its lease in the same write.
                if current is None or current.lease is None:
                    raise LeaseError("No active lease for this request.")
                if current.lease.token_digest != record.lease.token_digest:
                    raise LeaseError("Lease token does not match this request.")
                record = record.with_changes(lease=None)
            opened = record.lease is not None and (current is None or current.lease is None)
            attempts = record.attempts + 1 if opened else record.attempts
            saved = record.with_changes(version=record.version + 1, attempts=attempts)
            self._items[record.id] = saved
            return saved

    def append_event(
        self, request_id: str, event_type: str, actor_id: str, payload: dict[str, Any], token_digest: str
    ) -> None:
        with self._lock:
            self._fence(request_id, token_digest)
            self.events.append((request_id, event_type, actor_id, payload))

    def touch_session(self, request_id: str, token_digest: str) -> None:
        with self._lock:
            self._fence(request_id, token_digest)
        # Sessions exist only in PostgreSQL: nothing else to record here.

    def lock_request(self, request_id: str) -> AbstractContextManager[None]:
        return nullcontext()  # one process, and the store lock already serializes its writes

    def _fence(self, request_id: str, token_digest: str) -> None:
        """B1: a write is accepted only for the digest of the request's active lease. Caller holds self._lock."""
        current = self._items.get(request_id)
        if (
            current is None
            or current.lease is None
            or not hmac.compare_digest(current.lease.token_digest, token_digest)
        ):
            raise LeaseError("Lease token does not match this request.")

    def mark_lost_sessions(self, cutoff: datetime) -> int:
        return 0

    def agent_revoked(self, project_slug: str, holder: str) -> bool:
        return False  # sessions exist only in PostgreSQL


def demo_records() -> list[RequestRecord]:
    """MOCK requests for the laptop test loop only. Two projects, so scope checks can be tested.

    No account IDs, ARNs or real values. Replaced by real data with D3.
    """
    return [
        RequestRecord(
            id="req-0101",
            project_id="proj-demo",
            target_id="unified-uat",
            summary="Mock: private subnet in the mock VPC",
            state=RequestState.PENDING,
            configuration={
                "vpc_id": "vpc-mock-01",
                "cidr_block": "10.10.3.0/24",
                "availability_zone": "mock-az-a",
                "route_table_id": "rtb-mock-private",
                "subnet_name": "demo-private-c",
            },
        ),
        RequestRecord(
            id="req-0202",
            project_id="proj-other",
            target_id="unified-uat",
            summary="Mock: request in another project (scope test)",
            state=RequestState.PENDING,
            configuration={"vpc_id": "vpc-mock-01", "cidr_block": "10.10.4.0/24"},
        ),
        RequestRecord(
            id="req-0303",
            project_id="proj-demo",
            target_id="unified-uat",
            summary="Mock: security group for the mock VPC",
            state=RequestState.PENDING,
            configuration={
                "vpc_id": "vpc-mock-01",
                "name": "demo-app-sg",
                "description": "Demo security group (mock)",
                "ingress_port": "443",
                "ingress_cidr": "10.10.0.0/16",
            },
        ),
    ]
