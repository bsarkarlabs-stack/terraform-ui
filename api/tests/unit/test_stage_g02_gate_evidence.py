"""G02 gate evidence (host, no database): DbApprovalGate returns the approval id that simulated apply must record.

A scripted connection stands in for PostgreSQL. It returns one row per query in the order approval_for reads them.
The SQL itself is not executed here; it is covered by the database tests when a PostgreSQL 16 run is available.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from app.services import approval_db
from app.services.approval_db import DbApprovalGate, GateEvidence

NOW = datetime(2030, 1, 1, tzinfo=UTC)
PROJECT = uuid.UUID("00000000-0000-4000-8000-000000000001")
REQUEST = uuid.UUID("00000000-0000-4000-8000-000000000002")
PLAN = uuid.UUID("00000000-0000-4000-8000-000000000003")
APPROVAL = uuid.UUID("00000000-0000-4000-8000-000000000004")
APPROVER = uuid.UUID("00000000-0000-4000-8000-000000000005")
DIGEST = "1" * 64
TARGET = uuid.UUID("00000000-0000-4000-8000-000000000006")


class Result:
    def __init__(self, value: object) -> None:
        self._value = value

    def scalar_one_or_none(self) -> object:
        return self._value

    def first(self) -> object:
        return self._value


class ScriptedConnection:
    def __init__(self, rows: list[object]) -> None:
        self._rows = list(rows)

    def execute(self, _statement: object) -> Result:
        return Result(self._rows.pop(0))

    def __enter__(self) -> ScriptedConnection:
        return self

    def __exit__(self, *_exc: object) -> None:
        return None


class ScriptedEngine:
    def __init__(self, rows: list[object]) -> None:
        self._connection = ScriptedConnection(rows)

    def connect(self) -> ScriptedConnection:
        return self._connection


def latest(digest: str = DIGEST, expires_in: timedelta = timedelta(hours=1)) -> object:
    return SimpleNamespace(id=PLAN, plan_digest=digest, expires_at=NOW + expires_in, target_id=TARGET)


def approved_row() -> object:
    return SimpleNamespace(id=APPROVAL, approver_user_id=APPROVER, expires_at=NOW + timedelta(minutes=30))


def gate(rows: list[object]) -> DbApprovalGate:
    return DbApprovalGate(ScriptedEngine(rows), PROJECT, clock=lambda: NOW)  # type: ignore[arg-type]


@pytest.fixture(autouse=True)
def _plan_is_fresh(monkeypatch: pytest.MonkeyPatch) -> None:
    # The freshness query runs several SQL statements, which this scripted connection does not answer. Its real
    # queries are covered by the database tests. The tests below that need a stale plan change this stub.
    monkeypatch.setattr(approval_db, "plan_stale_reason", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(approval_db, "target_role", lambda *_args, **_kwargs: approval_db.APPROVER_TARGET_ROLE)


def test_evidence_carries_the_approval_id_and_the_approver() -> None:
    evidence = gate([REQUEST, latest(), approved_row(), None, "active", "approver"]).approval_for("req-0601", DIGEST)
    assert evidence == GateEvidence(
        request_id="req-0601",
        plan_digest=DIGEST,
        approver=str(APPROVER),
        approval_id=str(APPROVAL),
    )
    assert evidence is not None and evidence.approval_id == str(APPROVAL)


def test_a_digest_other_than_the_latest_plan_gets_no_evidence() -> None:
    assert gate([REQUEST, latest(digest="2" * 64)]).approval_for("req-0601", DIGEST) is None


def test_an_approval_already_used_by_a_simulated_run_gets_no_evidence() -> None:
    used = SimpleNamespace(id=uuid.uuid4())
    assert gate([REQUEST, latest(), approved_row(), used]).approval_for("req-0601", DIGEST) is None


def test_an_unknown_request_gets_no_evidence() -> None:
    assert gate([None]).approval_for("req-missing", DIGEST) is None


def test_the_evidence_type_has_the_fields_simulated_apply_reads() -> None:
    names = set(GateEvidence.__dataclass_fields__)
    assert {"request_id", "plan_digest", "approver", "approval_id"} <= names


def test_a_plan_that_is_no_longer_fresh_gets_no_evidence(monkeypatch: pytest.MonkeyPatch) -> None:
    # The gate rechecks freshness at consumption: a stale plan gets no evidence even when its approval is valid.
    monkeypatch.setattr(approval_db, "plan_stale_reason", lambda *_args, **_kwargs: "target_changed")
    assert (
        gate([REQUEST, latest(), approved_row(), None, "active", "approver"]).approval_for("req-0601", DIGEST) is None
    )


def test_an_approver_who_is_disabled_or_no_longer_an_approver_gets_no_evidence(monkeypatch: pytest.MonkeyPatch) -> None:
    # The approver is checked again at consumption. A disabled user, or one who lost the role, gets no evidence.
    assert (
        gate([REQUEST, latest(), approved_row(), None, "disabled", "approver"]).approval_for("req-0601", DIGEST) is None
    )
    assert gate([REQUEST, latest(), approved_row(), None, "active", None]).approval_for("req-0601", DIGEST) is None
    monkeypatch.setattr(approval_db, "target_role", lambda *_args, **_kwargs: "viewer")
    assert (
        gate([REQUEST, latest(), approved_row(), None, "active", "approver"]).approval_for("req-0601", DIGEST) is None
    )
