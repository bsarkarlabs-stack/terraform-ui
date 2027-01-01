"""G04 decision path on a scripted connection (host, no database): a rejection is recorded and audited with its reason,
a rejected plan cannot be approved later, and a self-approval is refused and audited.

decide() runs its queries in a fixed order. The scripted connection answers them in that order. The SQL is not executed
here; the real statements are covered by the database tests when a PostgreSQL 16 run is available.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest
from sqlalchemy.sql.dml import Insert

from app.services import approval_db
from app.services.approval_db import APPROVER_TARGET_ROLE, decide

NOW = datetime(2030, 1, 1, tzinfo=UTC)
PROJECT = uuid.UUID("00000000-0000-4000-8000-000000000101")
REQUEST = uuid.UUID("00000000-0000-4000-8000-000000000102")
PLAN = uuid.UUID("00000000-0000-4000-8000-000000000103")
REQUESTER = uuid.UUID("00000000-0000-4000-8000-000000000104")
APPROVER = uuid.UUID("00000000-0000-4000-8000-000000000105")
APPROVAL = uuid.UUID("00000000-0000-4000-8000-000000000106")
REASON = "not the right change"


class _Result:
    def __init__(self, value: object) -> None:
        self._value = value

    def first(self) -> object:
        return self._value

    def scalar_one(self) -> object:
        return self._value

    def scalar_one_or_none(self) -> object:
        return self._value


class _Conn:
    def __init__(self, answers: list[object]) -> None:
        self._answers = list(answers)
        self.statements: list[object] = []

    def execute(self, statement: object, *_args: object, **_kwargs: object) -> _Result:
        self.statements.append(statement)
        return _Result(self._answers.pop(0) if self._answers else None)


def _request_row(created_by: uuid.UUID = REQUESTER) -> object:
    return SimpleNamespace(
        request_id=REQUEST,
        sequence=1,
        plan_digest="1" * 64,
        commit_sha="a" * 40,
        target_id=uuid.UUID("00000000-0000-4000-8000-000000000107"),
        expires_at=NOW + timedelta(hours=1),
        created_by_user_id=created_by,
    )


def _existing(decision: str, expires_in: timedelta = timedelta(minutes=30)) -> object:
    return SimpleNamespace(id=APPROVAL, decision=decision, approver_user_id=APPROVER, expires_at=NOW + expires_in)


def _decide(conn: _Conn, decision: str) -> Any:
    return decide(
        conn,  # type: ignore[arg-type]
        project_id=PROJECT,
        plan_record_id=PLAN,
        approver_user_id=APPROVER,
        decision=decision,
        reason=REASON if decision == "rejected" else "",
        now=NOW,
        audit_login="test-approver",
    )


@pytest.fixture
def audited(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []

    def capture(_conn: object, **kwargs: Any) -> None:
        records.append(kwargs)

    monkeypatch.setattr(approval_db, "record", capture)
    monkeypatch.setattr(approval_db, "target_role", lambda *_args, **_kwargs: APPROVER_TARGET_ROLE)
    return records


def test_a_rejection_is_recorded_with_its_reason_and_audited(audited: list[dict[str, Any]]) -> None:
    # Answers in call order: request row, set_config, newest sequence, existing decision, user status,
    # member role, insert id.
    conn = _Conn([_request_row(), None, 1, None, "active", "approver", APPROVAL])
    result = _decide(conn, "rejected")
    assert result.refusal is None
    assert result.approval_id == APPROVAL
    inserts = [s for s in conn.statements if isinstance(s, Insert)]
    assert len(inserts) == 1
    params = inserts[0].compile().params
    assert params["decision"] == "rejected"
    assert params["reason"] == REASON
    assert len(audited) == 1
    assert audited[0]["action"] == "approval.decided"
    assert audited[0]["outcome"] == "allowed"
    assert audited[0]["detail"] == {"decision": "rejected", "plan_sequence": 1}


def test_a_rejected_plan_cannot_be_approved_later_and_the_refusal_is_audited(audited: list[dict[str, Any]]) -> None:
    conn = _Conn([_request_row(), None, 1, _existing("rejected"), "active", "approver"])
    result = _decide(conn, "approved")
    assert result.refusal == "already_decided"
    assert result.approval_id is None
    assert not [s for s in conn.statements if isinstance(s, Insert)]
    assert len(audited) == 1
    assert audited[0]["action"] == "approval.refused"
    assert audited[0]["outcome"] == "denied"
    assert audited[0]["detail"] == {"decision": "approved", "reason": "already_decided"}


def test_a_self_approval_is_refused_and_audited(audited: list[dict[str, Any]]) -> None:
    conn = _Conn([_request_row(created_by=APPROVER), None, 1, None, "active", "approver"])
    result = _decide(conn, "approved")
    assert result.refusal == "self_approval"
    assert not [s for s in conn.statements if isinstance(s, Insert)]
    assert [entry["action"] for entry in audited] == ["approval.refused"]
    assert audited[0]["detail"] == {"decision": "approved", "reason": "self_approval"}


def test_a_repeated_approval_by_the_same_active_approver_returns_the_same_result(audited: list[dict[str, Any]]) -> None:
    conn = _Conn([_request_row(), None, 1, _existing("approved"), "active", "approver"])
    result = _decide(conn, "approved")
    assert result.refusal is None
    assert result.approval_id == APPROVAL
    assert not [s for s in conn.statements if isinstance(s, Insert)]
    assert audited == []


def test_a_repeated_approval_by_a_disabled_approver_is_refused_and_returns_no_id(audited: list[dict[str, Any]]) -> None:
    conn = _Conn([_request_row(), None, 1, _existing("approved"), "disabled", "approver"])
    result = _decide(conn, "approved")
    assert result.refusal is not None
    assert result.approval_id is None
    assert not [s for s in conn.statements if isinstance(s, Insert)]


def test_a_repeated_approval_of_a_superseded_plan_is_refused_and_returns_no_id(audited: list[dict[str, Any]]) -> None:
    conn = _Conn([_request_row(), None, 2, _existing("approved"), "active", "approver"])
    result = _decide(conn, "approved")
    assert result.refusal == "plan_superseded"
    assert result.approval_id is None


def test_a_repeated_approval_after_the_approval_expired_is_refused(audited: list[dict[str, Any]]) -> None:
    conn = _Conn(
        [_request_row(), None, 1, _existing("approved", expires_in=-timedelta(minutes=1)), "active", "approver"]
    )
    result = _decide(conn, "approved")
    assert result.refusal == "already_decided"
    assert result.approval_id is None
