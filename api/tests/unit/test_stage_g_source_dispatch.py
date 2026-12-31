"""Stage G01 source promotion, simulated dispatch and run correlation (T-G01). Simulated only, no network.

Clauses covered:
- local source: the exact HEAD commit is read from a real local Git repository (source_head_sha).
- workflow ref and exact source SHA are separate controls (check_binding, build_dispatch).
- mismatched branch, tenant, account, role or backend is refused before simulated init (simulated_init).
- the dispatch carries the workflow ref in `ref` and the commit in `inputs`, never one for the other.
- secret values never enter a payload; secrets are passed as I03 reference names only.
- unknown run, mismatched correlation id and a secret-like callback value are refused and change nothing.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from app.secrets.reference import reset_references, revoke_reference, store_reference
from app.stage_g.run_correlation import (
    CallbackRefusedError,
    CorrelationMismatchError,
    RunCallback,
    RunRegistry,
    UnknownRunError,
)
from app.stage_g.source_binding import (
    Expectation,
    SourceBinding,
    SourceBindingError,
    check_binding,
    simulated_init,
    source_head_sha,
)
from app.stage_g.workflow_dispatch import (
    DispatchRefusedError,
    DispatchRequest,
    DummyProtectedWorkflow,
    SecretInPayloadError,
    build_dispatch,
    refuse_secret_payload,
)

PLANTED_VALUE = "hunter2hunter2"  # a synthetic canary, never a real credential
AWS_KEY = "AKIAIOSFODNN7EXAMPLE"
SHA = "0123456789abcdef0123456789abcdef01234567"
OTHER_SHA = "fedcba9876543210fedcba9876543210fedcba98"
CORRELATION = "c0ffee00c0ffee00c0ffee00c0ffee00"
REFERENCE = "projects/demo/workflow-ref"


@pytest.fixture(autouse=True)
def _clean_references() -> None:
    reset_references()
    yield
    reset_references()


@pytest.fixture
def expected() -> Expectation:
    return Expectation(
        tenant_id="tenant-a",
        account_id="123456789012",
        role_ref="role/plan-benign",
        backend="backend-benign",
        branch="release/app-1",
        workflow_ref="main",
    )


def _binding(**overrides: str) -> SourceBinding:
    values = {
        "tenant_id": "tenant-a",
        "account_id": "123456789012",
        "role_ref": "role/plan-benign",
        "backend": "backend-benign",
        "branch": "release/app-1",
        "source_sha": SHA,
        "workflow_ref": "main",
    }
    values.update(overrides)
    return SourceBinding(**values)


def _require_git() -> str:
    git = shutil.which("git")
    assert git is not None, "git must be on PATH for the local source test"
    return git


def _git(repo: Path, *args: str) -> str:
    completed = subprocess.run(  # noqa: S603 - fixed argv, no shell, git from PATH
        [_require_git(), "-C", str(repo), "-c", "user.name=sim", "-c", "user.email=sim@example.invalid", *args],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    return completed.stdout.strip()


# Clause: source identity is the exact HEAD commit of a local source.


def test_source_head_sha_is_exact_head_of_local_repo(tmp_path: Path) -> None:
    repo = tmp_path / "source"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "release/app-1")
    _git(repo, "commit", "-q", "--allow-empty", "-m", "first")
    first = source_head_sha(repo)
    _git(repo, "commit", "-q", "--allow-empty", "-m", "second")
    head = source_head_sha(repo)

    assert len(first) == 40 and len(head) == 40
    assert head == _git(repo, "rev-parse", "HEAD")
    assert first != head, "a commit made after the first read must move the bound SHA"


def test_source_head_sha_refuses_a_missing_path(tmp_path: Path) -> None:
    with pytest.raises(SourceBindingError) as refusal:
        source_head_sha(tmp_path / "does-not-exist")
    assert refusal.value.reason == "source_sha"


# Clause: mismatched branch, tenant, account, role or backend is refused before simulated init.


@pytest.mark.parametrize(
    ("reason", "field", "wrong"),
    [
        ("branch", "branch", "feature/unreviewed"),
        ("tenant", "tenant_id", "tenant-b"),
        ("account", "account_id", "210987654321"),
        ("role", "role_ref", "role/other-benign"),
        ("backend", "backend", "backend-other"),
    ],
)
def test_mismatch_is_refused_before_simulated_init(expected: Expectation, reason: str, field: str, wrong: str) -> None:
    calls: list[SourceBinding] = []

    with pytest.raises(SourceBindingError) as refusal:
        simulated_init(_binding(**{field: wrong}), expected, lambda binding: calls.append(binding))

    assert refusal.value.reason == reason
    assert calls == [], "simulated init must not run after a refused binding"
    assert wrong not in str(refusal.value), "the refusal names the reason, never the submitted value"


def test_matching_binding_runs_simulated_init_once(expected: Expectation) -> None:
    calls: list[SourceBinding] = []

    simulated_init(_binding(), expected, lambda binding: calls.append(binding))

    assert len(calls) == 1
    check_binding(_binding(), expected)


# Clause: workflow ref and exact source SHA are distinct controls.


def test_workflow_ref_equal_to_source_sha_is_refused(expected: Expectation) -> None:
    binding = _binding(workflow_ref=SHA)
    with pytest.raises(SourceBindingError) as refusal:
        check_binding(binding, expected)
    assert refusal.value.reason == "workflow_ref"


@pytest.mark.parametrize("bad_sha", ["0123456", SHA.upper(), "main", SHA + "0"])
def test_source_sha_must_be_an_exact_full_commit(expected: Expectation, bad_sha: str) -> None:
    with pytest.raises(SourceBindingError) as refusal:
        check_binding(_binding(source_sha=bad_sha), expected)
    assert refusal.value.reason == "source_sha"


@pytest.mark.parametrize("bad_ref", ["../main", "release/app-1/", "release app", "-main"])
def test_workflow_ref_must_be_a_plain_ref_name(expected: Expectation, bad_ref: str) -> None:
    with pytest.raises(SourceBindingError) as refusal:
        check_binding(_binding(workflow_ref=bad_ref), expected)
    assert refusal.value.reason == "workflow_ref"


def test_workflow_ref_must_be_the_registered_default(expected: Expectation) -> None:
    with pytest.raises(SourceBindingError) as refusal:
        check_binding(_binding(workflow_ref="release/app-1"), expected)
    assert refusal.value.reason == "workflow_ref"


# Clause: dispatch carries the workflow ref in `ref`, the commit in `inputs`, and a secret only as a reference name.


def _store_reference() -> None:
    store_reference(REFERENCE, fingerprint="sha256:" + "a" * 64)


def test_dispatch_keeps_workflow_ref_and_source_sha_apart(expected: Expectation) -> None:
    _store_reference()
    request = build_dispatch(
        _binding(),
        expected,
        request_id="req-demo-1",
        correlation_id=CORRELATION,
        secret_reference=REFERENCE,
    )

    assert request.ref == "main"
    assert "workflow_ref" not in request.inputs and "ref" not in request.inputs
    assert request.inputs["source_sha"] == SHA
    assert request.inputs["secret_reference"] == REFERENCE
    assert request.inputs["correlation_id"] == CORRELATION


def test_dispatch_checks_the_binding_first(expected: Expectation) -> None:
    _store_reference()
    with pytest.raises(SourceBindingError) as refusal:
        build_dispatch(
            _binding(tenant_id="tenant-b"),
            expected,
            request_id="req-demo-2",
            correlation_id=CORRELATION,
            secret_reference=REFERENCE,
        )
    assert refusal.value.reason == "tenant"


def test_dispatch_refuses_an_unknown_secret_reference(expected: Expectation) -> None:
    with pytest.raises(DispatchRefusedError) as refusal:
        build_dispatch(
            _binding(),
            expected,
            request_id="req-demo-3",
            correlation_id=CORRELATION,
            secret_reference="projects/demo/missing",  # noqa: S106 - a reference name, not a credential
        )
    assert refusal.value.reason == "secret reference unknown"


def test_dispatch_refuses_a_revoked_secret_reference(expected: Expectation) -> None:
    _store_reference()
    revoke_reference(REFERENCE)
    with pytest.raises(DispatchRefusedError) as refusal:
        build_dispatch(
            _binding(),
            expected,
            request_id="req-demo-4",
            correlation_id=CORRELATION,
            secret_reference=REFERENCE,
        )
    assert refusal.value.reason == "secret reference revoked"


def test_dispatch_refuses_a_secret_value_used_as_reference_name(expected: Expectation) -> None:
    with pytest.raises(DispatchRefusedError) as refusal:
        build_dispatch(
            _binding(),
            expected,
            request_id="req-demo-5",
            correlation_id=CORRELATION,
            secret_reference=AWS_KEY,
        )
    assert refusal.value.reason == "secret reference name"
    assert AWS_KEY not in str(refusal.value)


def test_dispatch_refuses_a_secret_value_in_the_payload(expected: Expectation) -> None:
    _store_reference()
    with pytest.raises(SecretInPayloadError) as refusal:
        build_dispatch(
            _binding(),
            expected,
            request_id=AWS_KEY,
            correlation_id=CORRELATION,
            secret_reference=REFERENCE,
        )
    assert AWS_KEY not in str(refusal.value)


def test_dispatch_refuses_a_malformed_correlation_id(expected: Expectation) -> None:
    _store_reference()
    with pytest.raises(DispatchRefusedError) as refusal:
        build_dispatch(
            _binding(),
            expected,
            request_id="req-demo-6",
            correlation_id=CORRELATION.upper(),
            secret_reference=REFERENCE,
        )
    assert refusal.value.reason == "correlation id"


@pytest.mark.parametrize(
    ("payload", "refused"),
    [
        ({"note": f"password={PLANTED_VALUE}"}, True),
        ({"note": "private key: -----BEGIN RSA PRIVATE KEY-----"}, True),
        ({"tokenizer": "cl100k_base", "lifetime_hours": "12"}, False),
        ({"token_count": "2048"}, False),
    ],
)
def test_payload_guard_refuses_secret_values_and_keeps_benign_text(payload: dict[str, str], refused: bool) -> None:
    if refused:
        with pytest.raises(SecretInPayloadError) as refusal:
            refuse_secret_payload(payload)
        assert PLANTED_VALUE not in str(refusal.value)
    else:
        refuse_secret_payload(payload)


# Dummy protected workflow: fake dispatch endpoint, in memory.


def test_dummy_workflow_accepts_only_the_default_ref(expected: Expectation) -> None:
    _store_reference()
    workflow = DummyProtectedWorkflow(default_ref="main")
    request = build_dispatch(
        _binding(), expected, request_id="req-demo-7", correlation_id=CORRELATION, secret_reference=REFERENCE
    )

    receipt = workflow.dispatch(request)

    assert receipt.simulated is True
    assert receipt.ref == "main"
    assert receipt.correlation_id == CORRELATION
    assert receipt.source_sha == SHA
    assert len(workflow.requests) == 1


def test_dummy_workflow_refuses_a_non_default_ref_and_records_nothing(expected: Expectation) -> None:
    _store_reference()
    workflow = DummyProtectedWorkflow(default_ref="main")
    request = build_dispatch(
        _binding(), expected, request_id="req-demo-8", correlation_id=CORRELATION, secret_reference=REFERENCE
    )
    off_ref = DispatchRequest(ref="release/app-1", inputs=request.inputs)

    with pytest.raises(DispatchRefusedError) as refusal:
        workflow.dispatch(off_ref)

    assert refusal.value.reason == "workflow ref is not the default branch"
    assert workflow.requests == []


def test_dummy_workflow_refuses_a_secret_value_in_inputs_and_records_nothing() -> None:
    workflow = DummyProtectedWorkflow(default_ref="main")
    leaked = DispatchRequest(
        ref="main",
        inputs={"correlation_id": CORRELATION, "source_sha": SHA, "note": f"password={PLANTED_VALUE}"},
    )

    with pytest.raises(SecretInPayloadError) as refusal:
        workflow.dispatch(leaked)

    assert PLANTED_VALUE not in str(refusal.value)
    assert workflow.requests == []


# Run correlation: timeline, unknown run, mismatched correlation id, secret-like callback value.


def _dispatched(expected: Expectation) -> tuple[RunRegistry, DummyProtectedWorkflow, DispatchRequest, int]:
    _store_reference()
    registry = RunRegistry()
    workflow = DummyProtectedWorkflow(default_ref="main")
    request = build_dispatch(
        _binding(), expected, request_id="req-demo-9", correlation_id=CORRELATION, secret_reference=REFERENCE
    )
    receipt = workflow.dispatch(request)
    registry.register(receipt, request)
    return registry, workflow, request, receipt.run_id


def _callback(run_id: int, **overrides: object) -> RunCallback:
    values: dict[str, object] = {
        "run_id": run_id,
        "correlation_id": CORRELATION,
        "source_sha": SHA,
        "ref": "main",
        "outcome": "succeeded",
        "summary": {"create": 1, "change": 0, "replace": 0, "destroy": 0},
    }
    values.update(overrides)
    return RunCallback(**values)  # type: ignore[arg-type]


def test_run_timeline_is_ordered_from_refusal_to_recorded_callback(expected: Expectation) -> None:
    timeline: list[str] = []
    _store_reference()
    registry = RunRegistry()
    workflow = DummyProtectedWorkflow(default_ref="main")

    def init(binding: SourceBinding) -> DispatchRequest:
        timeline.append("init")
        return build_dispatch(
            binding, expected, request_id="req-demo-10", correlation_id=CORRELATION, secret_reference=REFERENCE
        )

    request = simulated_init(_binding(), expected, init)
    timeline.append("dispatch-built")
    receipt = workflow.dispatch(request)
    timeline.append("dispatched")
    registry.register(receipt, request)
    timeline.append("registered")
    record = registry.record_callback(_callback(receipt.run_id))
    timeline.append("callback-recorded")

    assert timeline == ["init", "dispatch-built", "dispatched", "registered", "callback-recorded"]
    assert record.status == "called_back"
    assert record.outcome == "succeeded"
    assert dict(record.summary or {}) == {"create": 1, "change": 0, "replace": 0, "destroy": 0}


def test_timeline_for_a_wrong_branch_has_no_dispatch(expected: Expectation) -> None:
    _store_reference()
    timeline: list[str] = []
    workflow = DummyProtectedWorkflow(default_ref="main")

    def init(binding: SourceBinding) -> None:
        timeline.append("init")

    with pytest.raises(SourceBindingError):
        simulated_init(_binding(branch="feature/unreviewed"), expected, init)

    assert timeline == []
    assert workflow.requests == []


def test_unknown_run_is_refused(expected: Expectation) -> None:
    registry, _, _, run_id = _dispatched(expected)

    with pytest.raises(UnknownRunError):
        registry.record_callback(_callback(run_id + 999))
    with pytest.raises(UnknownRunError):
        registry.get(run_id + 999)
    with pytest.raises(UnknownRunError):
        registry.by_correlation("0" * 32)


@pytest.mark.parametrize(
    ("override", "field"),
    [
        ({"correlation_id": "d" * 32}, "correlation id"),
        ({"source_sha": OTHER_SHA}, "source sha"),
        ({"ref": "release/app-1"}, "workflow ref"),
    ],
)
def test_mismatched_callback_is_refused_and_changes_nothing(expected: Expectation, override: dict, field: str) -> None:
    registry, _, _, run_id = _dispatched(expected)

    with pytest.raises(CorrelationMismatchError) as refusal:
        registry.record_callback(_callback(run_id, **override))

    assert refusal.value.field == field
    assert registry.get(run_id).status == "dispatched"


def test_duplicate_callback_is_refused(expected: Expectation) -> None:
    registry, _, _, run_id = _dispatched(expected)
    registry.record_callback(_callback(run_id))

    with pytest.raises(CallbackRefusedError) as refusal:
        registry.record_callback(_callback(run_id, outcome="failed"))

    assert refusal.value.reason == "duplicate callback"
    assert registry.get(run_id).outcome == "succeeded"


@pytest.mark.parametrize(
    "summary",
    [
        {"create": 1, "change": 0, "replace": 0},
        {"create": 1, "change": 0, "replace": 0, "destroy": 0, "token_count": 5},
        {"create": True, "change": 0, "replace": 0, "destroy": 0},
        {"create": -1, "change": 0, "replace": 0, "destroy": 0},
    ],
)
def test_callback_summary_must_be_the_fixed_integer_counts(expected: Expectation, summary: dict) -> None:
    registry, _, _, run_id = _dispatched(expected)

    with pytest.raises(CallbackRefusedError) as refusal:
        registry.record_callback(_callback(run_id, summary=summary))

    assert refusal.value.reason == "summary"
    assert registry.get(run_id).status == "dispatched"


def test_secret_value_in_callback_is_refused_and_not_echoed(expected: Expectation) -> None:
    registry, _, _, run_id = _dispatched(expected)

    with pytest.raises(SecretInPayloadError) as refusal:
        registry.record_callback(_callback(run_id, outcome=f"failed password={PLANTED_VALUE}"))

    assert PLANTED_VALUE not in str(refusal.value)
    record = registry.get(run_id)
    assert record.status == "dispatched"
    assert record.outcome is None
    assert record.summary is None


def test_duplicate_dispatch_registration_is_refused(expected: Expectation) -> None:
    _store_reference()
    registry = RunRegistry()
    workflow = DummyProtectedWorkflow(default_ref="main")
    request = build_dispatch(
        _binding(), expected, request_id="req-demo-11", correlation_id=CORRELATION, secret_reference=REFERENCE
    )
    receipt = workflow.dispatch(request)
    registry.register(receipt, request)

    with pytest.raises(DispatchRefusedError) as refusal:
        registry.register(receipt, request)

    assert refusal.value.reason == "duplicate dispatch"
