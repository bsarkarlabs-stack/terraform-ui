"""K04 project activation and routing preview (T-K04). Flag project_activation, off by default.

Test-only identities, projects and references. No database, no AWS and no outside call: the router tests use a fake
engine that answers only the membership, project and audit statements that the request path makes.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.auth.identity import Identity, current_identity
from app.config import AppSettings
from app.routers import project_activation_api
from app.services.project_activation import (
    REASON_FIXTURE,
    Preview,
    RequestRow,
    Snapshot,
    StackRow,
    TargetRow,
    build_preview,
    evaluate_activation,
    is_fixture,
)

FLAG = "project_activation"
PROJECT_A = uuid.UUID(int=0xA1)
PROJECT_B = uuid.UUID(int=0xB2)  # same display name as PROJECT_A, a different tenant
MEMBER = uuid.UUID(int=0x51)


def _id(project: uuid.UUID, *parts: str) -> uuid.UUID:
    return uuid.uuid5(project, ":".join(parts))


def _target(project: uuid.UUID, key: str = "unified-uat", **overrides: Any) -> TargetRow:
    values: dict[str, Any] = {
        "id": _id(project, "target", key),
        "key": key,
        "label": "Unified UAT",
        "environment": "uat",
        "status": "active",
        "account_label": "UAT account",
        "account_ref": "acct-uat-1",
        "account_status": "active",
        "connection_status": "verified",
    }
    values.update(overrides)
    return TargetRow(**values)


def _stack(project: uuid.UUID, target: TargetRow, source_dir: str = "stacks/ec2", **overrides: Any) -> StackRow:
    values: dict[str, Any] = {
        "id": _id(project, "stack", target.key, source_dir),
        "target_id": target.id,
        "source_dir": source_dir,
        "state_key_ref": f"state-{target.key}-{source_dir.split('/')[-1]}",
        "status": "active",
        "repository_label": "platform-repo",
        "repository_status": "active",
    }
    values.update(overrides)
    return StackRow(**values)


def _request(
    project: uuid.UUID, code: str, target: TargetRow, stack: StackRow | None, state: str = "Pending"
) -> RequestRow:
    return RequestRow(code=code, state=state, target_id=target.id, stack_id=stack.id if stack else None)


def _snapshot(
    project: uuid.UUID,
    slug: str,
    targets: tuple[TargetRow, ...],
    stacks: tuple[StackRow, ...] = (),
    requests: tuple[RequestRow, ...] = (),
) -> Snapshot:
    return Snapshot(project_id=project, project_slug=slug, targets=targets, stacks=stacks, requests=requests)


def _routable_snapshot(project: uuid.UUID = PROJECT_A, slug: str = "acme-a") -> Snapshot:
    target = _target(project)
    stack = _stack(project, target)
    request = _request(project, "req-0101", target, stack)
    return _snapshot(project, slug, (target,), (stack,), (request,))


def _by_key(preview: Preview, key: str) -> list:
    return [route for route in preview.routes if route.target_key == key]


# --- fixtures and simulated targets -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "value",
    ["fixture-uat", "Simulated account", "acct-sandbox-demo", "acct-sim-7", "mock-vpc", "sim-east", "FIXTURE"],
)
def test_a_fixture_or_simulated_marker_is_detected(value: str) -> None:
    assert is_fixture(value)


@pytest.mark.parametrize("values", [("unified-uat", "UAT account", "acct-uat-1"), (None, None, None)])
def test_an_ordinary_reference_is_not_a_fixture(values: tuple[str | None, ...]) -> None:
    assert not is_fixture(*values)


@pytest.mark.parametrize(
    "target_kwargs",
    [
        {"key": "fixture-uat"},
        {"account_ref": "acct-sandbox-demo", "account_label": "Sandbox account"},
        {"account_label": "Simulated account", "account_ref": "acct-sim-1"},
    ],
)
def test_a_fixture_target_is_never_routable_even_when_verified(target_kwargs: dict[str, Any]) -> None:
    target = _target(PROJECT_A, **{"connection_status": "verified", **target_kwargs})
    stack = _stack(PROJECT_A, target)
    preview = build_preview(_snapshot(PROJECT_A, "acme-a", (target,), (stack,)))
    assert preview.eligible_target_keys == ()
    [route] = _by_key(preview, target.key)
    assert route.status == "blocked"
    assert route.reason == REASON_FIXTURE


def test_a_fixture_target_is_refused_as_live_with_a_clear_reason() -> None:
    target = _target(PROJECT_A, key="fixture-uat")
    stack = _stack(PROJECT_A, target)
    preview = build_preview(_snapshot(PROJECT_A, "acme-a", (target,), (stack,)))
    code, refused = evaluate_activation(preview, requested_keys=["fixture-uat"], preview_digest=preview.digest)
    assert code == "not_eligible"
    assert refused[0].target_key == "fixture-uat"
    assert "can never be activated as a live target" in refused[0].reason


# --- eligibility table: exact, ambiguous, stale, missing and wrong-project records --------------------------------


def _eligibility_cases() -> Iterator[tuple[str, Snapshot, str, str | None]]:
    p = PROJECT_A
    exact_target = _target(p, key="exact")
    exact = _snapshot(p, "acme-a", (exact_target,), (_stack(p, exact_target),))
    yield "exact: verified account and active repository", exact, "routable", None

    ambiguous_target = _target(p, key="ambiguous")
    good = _stack(p, ambiguous_target, "stacks/a")
    bad = _stack(p, ambiguous_target, "stacks/b", repository_status="unverified")
    yield (
        "ambiguous: one routable stack and one stale stack on the same target",
        _snapshot(p, "acme-a", (ambiguous_target,), (good, bad)),
        "mixed",
        None,
    )

    stale_target = _target(p, key="stale", connection_status="unverified")
    yield (
        "stale: account connection not verified",
        _snapshot(p, "acme-a", (stale_target,), (_stack(p, stale_target),)),
        "blocked",
        "The AWS account reference is not verified.",
    )

    missing_target = _target(p, key="missing", account_label=None, account_ref=None, account_status=None)
    yield (
        "missing: target has no AWS account reference",
        _snapshot(p, "acme-a", (missing_target,), (_stack(p, missing_target),)),
        "blocked",
        "The target has no AWS account reference.",
    )

    nostack_target = _target(p, key="nostack")
    yield (
        "missing: target has no stack",
        _snapshot(p, "acme-a", (nostack_target,)),
        "blocked",
        "No enabled stack is mapped to this target.",
    )


_CASES = list(_eligibility_cases())


@pytest.mark.parametrize(
    ("name", "snapshot", "expected", "reason"), _CASES, ids=[case[0].split(":")[0] for case in _CASES]
)
def test_eligibility_table(name: str, snapshot: Snapshot, expected: str, reason: str | None) -> None:
    preview = build_preview(snapshot)
    if expected == "routable":
        assert preview.eligible_target_keys == tuple(t.key for t in snapshot.targets)
        assert all(route.status == "routable" for route in preview.routes)
    elif expected == "mixed":
        statuses = {route.stack_source_dir: route.status for route in preview.routes}
        assert statuses == {"stacks/a": "routable", "stacks/b": "blocked"}
        assert preview.eligible_target_keys == ("ambiguous",)
        assert [route.reason for route in preview.routes if route.status == "blocked"] == [
            "The stack's repository connection is not verified."
        ]
    else:
        assert preview.eligible_target_keys == ()
        assert [route.reason for route in preview.routes] == [reason]


def test_a_wrong_project_request_or_stack_is_never_routed() -> None:
    mine = _target(PROJECT_A, key="unified-uat")
    my_stack = _stack(PROJECT_A, mine)
    theirs = _target(PROJECT_B, key="unified-uat")  # same key, another tenant: its id is not in this snapshot
    their_stack = _stack(PROJECT_B, theirs)
    snapshot = _snapshot(
        PROJECT_A,
        "acme-a",
        (mine,),
        (my_stack,),
        (
            _request(PROJECT_A, "req-0001", mine, my_stack),
            RequestRow(code="req-0002", state="Pending", target_id=theirs.id, stack_id=their_stack.id),
        ),
    )
    preview = build_preview(snapshot)
    assert [change.code for change in preview.changes] == ["req-0001"]
    assert preview.changes_total == 1
    assert all(route.stack_source_dir == "stacks/ec2" for route in preview.routes)


# --- routing preview content --------------------------------------------------------------------------------------


def test_preview_lists_each_route_and_where_each_change_goes() -> None:
    snapshot = _routable_snapshot()
    preview = build_preview(snapshot)
    [route] = preview.routes
    assert (route.target_key, route.stack_source_dir, route.status) == ("unified-uat", "stacks/ec2", "routable")
    assert route.repository_label == "platform-repo"
    [change] = preview.changes
    assert (change.code, change.target_key, change.stack_source_dir, change.status) == (
        "req-0101",
        "unified-uat",
        "stacks/ec2",
        "routable",
    )
    assert preview.eligible_target_keys == ("unified-uat",)


def test_a_change_with_no_stack_is_blocked_with_a_reason() -> None:
    target = _target(PROJECT_A)
    stack = _stack(PROJECT_A, target)
    snapshot = _snapshot(PROJECT_A, "acme-a", (target,), (stack,), (_request(PROJECT_A, "req-0200", target, None),))
    [change] = build_preview(snapshot).changes
    assert change.status == "blocked"
    assert change.reason == "The change has no stack selected."


def test_the_digest_changes_when_the_routing_changes() -> None:
    base = _routable_snapshot()
    digest = build_preview(base).digest
    target = base.targets[0]
    disabled = replace(target, status="disabled")
    changed = replace(base, targets=(disabled,))
    assert build_preview(changed).digest != digest
    assert build_preview(base).digest == digest  # deterministic


def test_the_digest_is_bound_to_the_project_id_and_slug() -> None:
    a = build_preview(_routable_snapshot(PROJECT_A, "acme-a"))
    b = build_preview(_routable_snapshot(PROJECT_B, "acme-b"))
    assert a.digest != b.digest


# --- same display name: two tenants never share configuration -----------------------------------------------------


def test_two_projects_with_the_same_display_name_never_share_configuration() -> None:
    """Both projects are called 'Acme' and both have a target called unified-uat. Keys are the project id and slug,
    so each preview shows only its own stack, and a digest from one tenant cannot activate the other."""
    a = _routable_snapshot(PROJECT_A, "acme-a")
    target_b = _target(PROJECT_B, key="unified-uat", account_ref="acct-uat-2")
    stack_b = _stack(PROJECT_B, target_b, "stacks/ec2-b")
    b = _snapshot(PROJECT_B, "acme-b", (target_b,), (stack_b,), (_request(PROJECT_B, "req-0101", target_b, stack_b),))

    preview_a = build_preview(a)
    preview_b = build_preview(b)
    assert {route.stack_source_dir for route in preview_a.routes} == {"stacks/ec2"}
    assert {route.stack_source_dir for route in preview_b.routes} == {"stacks/ec2-b"}
    assert preview_a.project_slug == "acme-a" and preview_b.project_slug == "acme-b"
    assert preview_a.digest != preview_b.digest

    code, _ = evaluate_activation(preview_b, requested_keys=["unified-uat"], preview_digest=preview_a.digest)
    assert code == "stale_preview"  # tenant A's reviewed routing cannot activate tenant B


def test_the_same_request_code_in_two_projects_is_bound_to_its_own_digest() -> None:
    """The displayed change is the same text in both tenants, but the digest that activation checks differs, so a
    preview of one tenant cannot be replayed against the other."""
    a = build_preview(_routable_snapshot(PROJECT_A, "acme-a"))
    b = build_preview(_routable_snapshot(PROJECT_B, "acme-b"))
    assert a.changes == b.changes
    assert a.digest != b.digest


# --- activation refusals ------------------------------------------------------------------------------------------


def test_activation_refuses_a_stale_preview_digest() -> None:
    preview = build_preview(_routable_snapshot())
    code, refused = evaluate_activation(preview, requested_keys=["unified-uat"], preview_digest="0" * 64)
    assert (code, refused) == ("stale_preview", ())


def test_activation_refuses_an_unknown_target_key() -> None:
    preview = build_preview(_routable_snapshot())
    code, refused = evaluate_activation(preview, requested_keys=["nope"], preview_digest=preview.digest)
    assert code == "unknown_target"
    assert refused[0].target_key == "nope"


def test_activation_accepts_a_routable_target_under_the_reviewed_digest() -> None:
    preview = build_preview(_routable_snapshot())
    assert evaluate_activation(preview, requested_keys=["unified-uat"], preview_digest=preview.digest) == (None, ())


def test_activation_refuses_an_unverified_target_and_names_it() -> None:
    target = _target(PROJECT_A, connection_status="unverified")
    preview = build_preview(_snapshot(PROJECT_A, "acme-a", (target,), (_stack(PROJECT_A, target),)))
    code, refused = evaluate_activation(preview, requested_keys=["unified-uat"], preview_digest=preview.digest)
    assert code == "not_eligible"
    assert refused[0].reason == "The AWS account reference is not verified."


# --- HTTP: flag, role and the activation path, with a fake engine -------------------------------------------------


class _Result:
    def __init__(self, value: Any = None) -> None:
        self._value = value

    def scalar_one_or_none(self) -> Any:
        return self._value

    def scalar_one(self) -> Any:
        return self._value


class _FakeConn:
    """Answers only the membership, project and audit statements of the request path."""

    def __init__(self, project_id: uuid.UUID, role: str | None, audit: list[dict[str, Any]]) -> None:
        self._project_id = project_id
        self._role = role
        self.audit = audit

    def execute(self, statement: Any) -> _Result:
        text = str(statement)
        if text.startswith("INSERT"):
            self.audit.append(dict(statement.compile().params))
            return _Result()
        if "FROM project_memberships" in text:
            return _Result(self._role)
        if "FROM projects" in text:
            return _Result(self._project_id)
        raise AssertionError(f"unexpected statement: {text[:80]}")


class _FakeEngine:
    def __init__(self, conn: _FakeConn) -> None:
        self._conn = conn

    @contextmanager
    def begin(self) -> Iterator[_FakeConn]:
        yield self._conn

    @contextmanager
    def connect(self) -> Iterator[_FakeConn]:
        yield self._conn


def _app(*, features: frozenset[str], project: uuid.UUID, role: str | None, audit: list[dict[str, Any]]) -> FastAPI:
    """Only the K04 router, with the same settings object the flag check reads. app.main is not imported, so this
    runs without the full start-up chain. The registration of both routes on the real app is asserted in
    tests/db/test_k04_activation_tenant_isolation.py (test_both_k04_routes_are_registered_on_the_app)."""
    app = FastAPI()
    app.state.app_settings = replace(AppSettings.from_env(), features=features)
    app.include_router(project_activation_api.router)
    app.dependency_overrides[current_identity] = lambda: Identity(MEMBER, "test-member", False)
    app.state.engine = _FakeEngine(_FakeConn(project, role, audit))
    return app


def _client(
    snapshot: Snapshot | None,
    *,
    role: str | None = "admin",
    features: frozenset[str] = frozenset({FLAG}),
    audit: list[dict[str, Any]] | None = None,
    digests: dict[str, set[str]] | None = None,
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[TestClient, list[dict[str, Any]]]:  # type: ignore[no-untyped-def]
    audit_rows: list[dict[str, Any]] = [] if audit is None else audit
    project = snapshot.project_id if snapshot else PROJECT_A
    app = _app(features=features, project=project, role=role, audit=audit_rows)
    if snapshot is not None:
        monkeypatch.setattr(project_activation_api, "load_snapshot", lambda conn, pid, slug: snapshot)
    monkeypatch.setattr(project_activation_api, "read_activation_digests", lambda conn, pid: digests or {})
    return TestClient(app), audit_rows


def test_flag_off_answers_404_for_preview_and_activation(monkeypatch: pytest.MonkeyPatch) -> None:
    client, _ = _client(_routable_snapshot(), features=frozenset(), monkeypatch=monkeypatch)
    assert client.get("/api/v1/projects/acme-a/activation/preview").status_code == 404
    response = client.post(
        "/api/v1/projects/acme-a/activation",
        json={"preview_digest": "a" * 64, "target_keys": ["unified-uat"]},
    )
    assert response.status_code == 404


@pytest.mark.parametrize("role", ["viewer", "requester", "approver", "auditor"])
def test_a_member_without_the_admin_role_is_refused_and_audited(role: str, monkeypatch: pytest.MonkeyPatch) -> None:
    client, audit = _client(_routable_snapshot(), role=role, monkeypatch=monkeypatch)
    assert client.get("/api/v1/projects/acme-a/activation/preview").status_code == 403
    response = client.post(
        "/api/v1/projects/acme-a/activation",
        json={"preview_digest": "a" * 64, "target_keys": ["unified-uat"]},
    )
    assert response.status_code == 403
    denials = [row for row in audit if row.get("action") == "access.denied"]
    assert len(denials) == 2
    assert all(row["detail"] == {"permission": "manage_project", "role": role} for row in denials)


def test_a_non_member_gets_404_not_403(monkeypatch: pytest.MonkeyPatch) -> None:
    client, audit = _client(_routable_snapshot(), role=None, monkeypatch=monkeypatch)
    assert client.get("/api/v1/projects/acme-a/activation/preview").status_code == 404
    denials = [row for row in audit if row.get("action") == "access.denied"]
    assert len(denials) == 1
    assert denials[0]["detail"] == {"permission": "manage_project", "role": "none"}


def test_the_project_activation_flag_is_off_in_settings_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SBE_FEATURE_FLAGS", raising=False)
    settings = AppSettings.from_env()
    assert FLAG not in settings.features


def test_an_admin_sees_the_routing_preview_for_their_project(monkeypatch: pytest.MonkeyPatch) -> None:
    client, _ = _client(_routable_snapshot(), monkeypatch=monkeypatch)
    body = client.get("/api/v1/projects/acme-a/activation/preview").json()
    assert body["project_slug"] == "acme-a"
    assert body["eligible_target_keys"] == ["unified-uat"]
    assert body["routes"][0]["stack_source_dir"] == "stacks/ec2"
    assert body["changes"][0]["code"] == "req-0101"
    assert body["active_target_keys"] == []
    assert len(body["digest"]) == 64


def test_an_admin_activates_a_routable_target_under_the_reviewed_digest(monkeypatch: pytest.MonkeyPatch) -> None:
    client, audit = _client(_routable_snapshot(), monkeypatch=monkeypatch)
    digest = client.get("/api/v1/projects/acme-a/activation/preview").json()["digest"]
    response = client.post(
        "/api/v1/projects/acme-a/activation",
        json={"preview_digest": digest, "target_keys": ["unified-uat"]},
    )
    assert response.status_code == 201
    assert response.json() == {"project_slug": "acme-a", "digest": digest, "activated_target_keys": ["unified-uat"]}
    [row] = [r for r in audit if r.get("action") == "target.activate"]
    assert row["outcome"] == "allowed" and row["target_id"] == "unified-uat"
    assert row["detail"] == {"code": digest, "count": 1}


def test_an_admin_cannot_activate_a_fixture_target(monkeypatch: pytest.MonkeyPatch) -> None:
    target = _target(PROJECT_A, key="fixture-uat")
    stack = _stack(PROJECT_A, target)
    client, audit = _client(_snapshot(PROJECT_A, "acme-a", (target,), (stack,)), monkeypatch=monkeypatch)
    digest = client.get("/api/v1/projects/acme-a/activation/preview").json()["digest"]
    response = client.post(
        "/api/v1/projects/acme-a/activation",
        json={"preview_digest": digest, "target_keys": ["fixture-uat"]},
    )
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "not_eligible"
    assert "can never be activated as a live target" in response.json()["detail"]["refused"][0]["reason"]
    assert [r["outcome"] for r in audit if r.get("action") == "target.activate"] == ["denied"]


def test_a_stale_digest_is_refused_with_409(monkeypatch: pytest.MonkeyPatch) -> None:
    client, _ = _client(_routable_snapshot(), monkeypatch=monkeypatch)
    response = client.post(
        "/api/v1/projects/acme-a/activation",
        json={"preview_digest": "f" * 64, "target_keys": ["unified-uat"]},
    )
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "stale_preview"


@pytest.mark.parametrize(
    "body",
    [
        {"preview_digest": "a" * 64, "target_keys": []},
        {"preview_digest": "not-a-digest", "target_keys": ["unified-uat"]},
        {"preview_digest": "a" * 64, "target_keys": ["unified-uat"], "project_name": "Acme"},
    ],
)
def test_malformed_activation_input_is_refused_before_any_write(
    body: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, audit = _client(_routable_snapshot(), monkeypatch=monkeypatch)
    response = client.post("/api/v1/projects/acme-a/activation", json=body)
    assert response.status_code == 422
    assert audit == []


def test_the_activation_state_reads_only_the_current_digest(monkeypatch: pytest.MonkeyPatch) -> None:
    snapshot = _routable_snapshot()
    digest = build_preview(snapshot).digest
    client, _ = _client(snapshot, digests={"unified-uat": {digest}}, monkeypatch=monkeypatch)
    body = client.get("/api/v1/projects/acme-a/activation/preview").json()
    assert body["active_target_keys"] == ["unified-uat"]
    assert body["stale_activation"] is False


def test_an_activation_under_an_older_routing_is_reported_as_stale(monkeypatch: pytest.MonkeyPatch) -> None:
    client, _ = _client(_routable_snapshot(), digests={"unified-uat": {"e" * 64}}, monkeypatch=monkeypatch)
    body = client.get("/api/v1/projects/acme-a/activation/preview").json()
    assert body["active_target_keys"] == []
    assert body["stale_activation"] is True


# --- review fixes: a fixture label on a normal key, copy and input limits -----------------------------------------


@pytest.mark.parametrize("label", ["Simulated UAT", "Fixture target", "Mock staging"])
def test_a_fixture_label_on_a_normal_key_is_refused_even_with_a_verified_account(label: str) -> None:
    target = _target(PROJECT_A, key="unified-uat", label=label)  # normal key, verified account, real-looking account
    stack = _stack(PROJECT_A, target)
    preview = build_preview(_snapshot(PROJECT_A, "acme-a", (target,), (stack,)))
    assert preview.eligible_target_keys == ()
    [route] = _by_key(preview, "unified-uat")
    assert route.status == "blocked" and route.reason == REASON_FIXTURE
    code, refused = evaluate_activation(preview, requested_keys=["unified-uat"], preview_digest=preview.digest)
    assert code == "not_eligible"
    assert refused[0].reason == REASON_FIXTURE


def test_a_normal_target_with_a_normal_label_is_still_routable() -> None:
    target = _target(PROJECT_A, key="unified-uat", label="Unified UAT")
    stack = _stack(PROJECT_A, target)
    preview = build_preview(_snapshot(PROJECT_A, "acme-a", (target,), (stack,)))
    assert preview.eligible_target_keys == ("unified-uat",)
    assert evaluate_activation(preview, requested_keys=["unified-uat"], preview_digest=preview.digest) == (None, ())


def test_a_disabled_repository_connection_has_its_own_reason() -> None:
    target = _target(PROJECT_A)
    stack = _stack(PROJECT_A, target, repository_status="disabled")
    preview = build_preview(_snapshot(PROJECT_A, "acme-a", (target,), (stack,)))
    [route] = _by_key(preview, "unified-uat")
    assert route.reason == "The stack's repository connection is disabled."


def test_an_unknown_target_key_is_not_echoed_in_the_400_body(monkeypatch: pytest.MonkeyPatch) -> None:
    client, _ = _client(_routable_snapshot(), monkeypatch=monkeypatch)
    digest = client.get("/api/v1/projects/acme-a/activation/preview").json()["digest"]
    response = client.post(
        "/api/v1/projects/acme-a/activation",
        json={"preview_digest": digest, "target_keys": ["zz-not-a-target"]},
    )
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "unknown_target"
    assert "zz-not-a-target" not in response.text


def test_an_overlong_target_key_is_refused_before_any_write(monkeypatch: pytest.MonkeyPatch) -> None:
    client, audit = _client(_routable_snapshot(), monkeypatch=monkeypatch)
    digest = client.get("/api/v1/projects/acme-a/activation/preview").json()["digest"]
    response = client.post(
        "/api/v1/projects/acme-a/activation",
        json={"preview_digest": digest, "target_keys": ["x" * 65]},
    )
    assert response.status_code == 422
    assert audit == []
