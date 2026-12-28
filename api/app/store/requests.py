"""Request store interface and the in-memory implementation (test loop step 2).

The rest of the code talks only to `RequestStore`. The Postgres implementation replaces
`InMemoryRequestStore` when the database tables (D3) are approved. Until then, requests are
lost on restart, which is accepted for the laptop test loop.

Records hold no secrets. The lease keeps only the token's digest (see app/domain/leases.py).
"""

from __future__ import annotations

import threading
from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import Protocol

from app.domain.leases import Lease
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

    def with_changes(self, **changes: object) -> RequestRecord:
        return replace(self, **changes)  # type: ignore[arg-type]


class RequestStore(Protocol):
    def list_all(self) -> list[RequestRecord]: ...

    def get(self, request_id: str) -> RequestRecord | None: ...

    def put(self, record: RequestRecord) -> None: ...


class InMemoryRequestStore:
    def __init__(self, records: Iterable[RequestRecord] = ()) -> None:
        self._lock = threading.Lock()
        self._items: dict[str, RequestRecord] = {}
        for record in records:
            self._items[record.id] = record

    def list_all(self) -> list[RequestRecord]:
        with self._lock:
            return sorted(self._items.values(), key=lambda r: r.id)

    def get(self, request_id: str) -> RequestRecord | None:
        with self._lock:
            return self._items.get(request_id)

    def put(self, record: RequestRecord) -> None:
        with self._lock:
            self._items[record.id] = record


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
