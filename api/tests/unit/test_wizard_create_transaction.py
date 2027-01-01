"""Create Project wizard, create route (tasks 1-3): one transaction for project, repository and draft status, the
status and warning; and suggested targets. Host tests only: a fake engine records commit and rollback, no PostgreSQL.
The real PostgreSQL behaviour is in tests/db/test_wizard_repository_on_create.py."""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from app.auth.identity import Identity
from app.routers import project_drafts_api as api
from app.routers.project_admin_api import TargetIn
from app.services import project_wizard as wiz

TAGS = {
    "Project": "payments",
    "Environment": "uat",
    "Owner": "platform-team",
    "Application": "ledger api",
    "CostCenter": "CC-1042",
    "BusinessUnit": "Finance",
    "ManagedBy": "terraform",
    "DataClassification": "confidential",
    "Criticality": "high",
}


def _payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "project": {
            "slug": "payments-uat",
            "name": "Payments UAT",
            "description": "",
            "tags": dict(TAGS),
            "custom_tags": [],
        },
        "git": {
            "provider": "github",
            "repository_url": "https://github.com/example-org/payments-terraform",
            "default_branch": "main",
            "branches": ["main"],
        },
        "terraform": {"directory": "envs/uat"},
    }
    payload.update(overrides)
    return payload


class _Result:
    def __init__(self, row: SimpleNamespace | None) -> None:
        self._row = row

    def first(self) -> SimpleNamespace | None:
        return self._row


class _Conn:
    """Answers the locked draft select with the draft's status and the payload as it is at that moment."""

    def __init__(self, draft_status: str | None, payload_source: Any) -> None:
        self.draft_status = draft_status
        self.payload_source = payload_source
        self.slug_taken = False
        self.statements: list[str] = []

    def execute(self, statement: Any) -> _Result:
        text = " ".join(str(statement).split())
        self.statements.append(text)
        if "FOR UPDATE" in text:
            return _Result(SimpleNamespace(status=self.draft_status, payload=self.payload_source()))
        if "FROM projects" in text:
            return _Result(SimpleNamespace(id=1) if self.slug_taken else None)
        return _Result(None)


class _FakeEngine:
    """begin() is a write transaction that records commit or rollback; connect() is a read that records nothing."""

    def __init__(self, draft_status: str | None = "draft", payload_source: Any = dict) -> None:
        self.conn = _Conn(draft_status, payload_source)
        self.outcomes: list[str] = []

    @property
    def committed(self) -> bool:
        return "commit" in self.outcomes

    @property
    def rolled_back(self) -> bool:
        return "rollback" in self.outcomes

    def begin(self) -> _Tx:
        return _Tx(self, record=True)

    def connect(self) -> _Tx:
        return _Tx(self, record=False)


class _Tx:
    def __init__(self, engine: _FakeEngine, record: bool) -> None:
        self._engine = engine
        self._record = record

    def __enter__(self) -> _Conn:
        return self._engine.conn

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
        if self._record:
            self._engine.outcomes.append("rollback" if exc_type is not None else "commit")
        return False


@pytest.fixture
def admin() -> Identity:
    return Identity(user_id=uuid.uuid4(), login="wizard-admin", platform_admin=True)


@pytest.fixture
def wiring(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Puts a fake engine and a fixed draft behind the route. Each test changes what it needs."""
    state: dict[str, Any] = {"payload": _payload(), "inserted": [], "recorded": []}
    state["engine"] = _FakeEngine(payload_source=lambda: state["payload"])
    monkeypatch.setattr(api, "runtime_engine", lambda request: state["engine"])

    def _insert(conn: Any, identity: Identity, body: Any) -> uuid.UUID:
        project_id = uuid.uuid4()
        state["inserted"].append((body.slug, project_id))
        return project_id

    monkeypatch.setattr(api, "insert_project", _insert)
    monkeypatch.setattr(api, "record", lambda conn, **kwargs: state["recorded"].append(kwargs))
    return state


def _create(admin: Identity) -> dict[str, Any]:
    return api.create(uuid.uuid4(), SimpleNamespace(), admin)


def test_success_commits_once_with_the_draft_marked_created(wiring: dict[str, Any], admin: Identity) -> None:
    result = _create(admin)
    statements = wiring["engine"].conn.statements
    assert wiring["engine"].committed is True
    assert wiring["engine"].rolled_back is False
    # The draft row is locked and then marked created, in the same transaction as the project.
    assert any("FOR UPDATE" in text for text in statements)
    assert any(text.startswith("UPDATE project_drafts") for text in statements)
    assert result["slug"] == "payments-uat"
    assert result["repository"] == {"status": "recorded"}
    assert result["warning"] is None


def test_the_draft_is_locked_and_its_payload_is_read_before_any_write(wiring: dict[str, Any], admin: Identity) -> None:
    _create(admin)
    statements = wiring["engine"].conn.statements
    # The first statement of the transaction is the locked read of status and payload, so no write runs before it,
    # and the draft is marked created last.
    assert "FOR UPDATE" in statements[0]
    assert "payload" in statements[0]
    assert statements[-1].startswith("UPDATE project_drafts")


def test_a_save_that_loses_the_race_to_a_create_is_refused_and_changes_nothing(
    admin: Identity, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The save's UPDATE carries the status condition, so when the create committed first the update matches no row:
    the save answers 409 and the transaction rolls back."""
    engine = _FakeEngine(draft_status="draft")
    monkeypatch.setattr(api, "runtime_engine", lambda request: engine)
    monkeypatch.setattr(api, "_owned", lambda conn, draft_id, identity: SimpleNamespace(status="draft", payload={}))
    with pytest.raises(HTTPException) as refused:
        api.save_draft(uuid.uuid4(), api.DraftSaveIn(payload=_payload()), SimpleNamespace(), admin)
    assert refused.value.status_code == 409
    assert refused.value.detail == api.DRAFT_CREATED_DETAIL
    assert engine.rolled_back is True
    assert "status !=" in engine.conn.statements[-1]


def test_a_failing_repository_step_rolls_back_the_whole_create(
    wiring: dict[str, Any], admin: Identity, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _boom(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("repository insert failed")

    monkeypatch.setattr(api, "_record_repository", _boom)
    with pytest.raises(RuntimeError):
        _create(admin)
    assert wiring["engine"].rolled_back is True
    assert wiring["engine"].committed is False


def test_a_draft_created_by_a_concurrent_request_is_refused_inside_the_transaction(
    wiring: dict[str, Any], admin: Identity
) -> None:
    wiring["engine"].conn.draft_status = "created"
    with pytest.raises(HTTPException) as refused:
        _create(admin)
    assert refused.value.status_code == 409
    assert refused.value.detail == api.DRAFT_CREATED_DETAIL
    assert wiring["engine"].rolled_back is True
    assert wiring["inserted"] == []


class _PgError(Exception):
    """Stands in for the driver's error: PostgreSQL names the violated constraint in diag.constraint_name."""

    def __init__(self, constraint: str) -> None:
        super().__init__("violates constraint")
        self.diag = SimpleNamespace(constraint_name=constraint)


def test_a_slug_already_in_the_projects_table_is_refused_before_any_write(
    wiring: dict[str, Any], admin: Identity
) -> None:
    wiring["engine"].conn.slug_taken = True
    with pytest.raises(HTTPException) as refused:
        _create(admin)
    assert refused.value.status_code == 409
    assert refused.value.detail == api.PROJECT_SLUG_TAKEN_DETAIL
    assert wiring["inserted"] == []
    assert wiring["engine"].committed is False


def test_a_slug_unique_violation_rolls_back_and_is_worded_for_the_draft(
    wiring: dict[str, Any], admin: Identity, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _taken(conn: Any, identity: Identity, body: Any) -> None:
        raise IntegrityError("insert", {}, _PgError(api.PROJECTS_SLUG_CONSTRAINT))

    monkeypatch.setattr(api, "insert_project", _taken)
    with pytest.raises(HTTPException) as refused:
        _create(admin)
    assert refused.value.status_code == 409
    assert refused.value.detail == api.PROJECT_SLUG_TAKEN_DETAIL
    assert wiring["engine"].rolled_back is True


def test_any_other_integrity_failure_is_not_reported_as_a_taken_slug(
    wiring: dict[str, Any], admin: Identity, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _other(*args: Any, **kwargs: Any) -> None:
        raise IntegrityError("insert", {}, _PgError("uq_repository_connections_project_label"))

    monkeypatch.setattr(api, "_record_repository", _other)
    with pytest.raises(HTTPException) as refused:
        _create(admin)
    assert refused.value.status_code == 500
    assert refused.value.detail == api.PROJECT_NOT_CREATED_DETAIL
    assert refused.value.detail != api.PROJECT_SLUG_TAKEN_DETAIL
    assert wiring["engine"].rolled_back is True
    assert wiring["engine"].committed is False


def test_an_integrity_error_without_a_constraint_name_is_not_reported_as_a_taken_slug(
    wiring: dict[str, Any], admin: Identity, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _unnamed(conn: Any, identity: Identity, body: Any) -> None:
        raise IntegrityError("insert", {}, Exception("duplicate key"))

    monkeypatch.setattr(api, "insert_project", _unnamed)
    with pytest.raises(HTTPException) as refused:
        _create(admin)
    assert refused.value.status_code == 500
    assert refused.value.detail == api.PROJECT_NOT_CREATED_DETAIL


def test_non_github_repository_is_reported_with_a_reason_and_a_warning(wiring: dict[str, Any], admin: Identity) -> None:
    wiring["payload"] = _payload(
        git={
            "provider": "gitlab",
            "repository_url": "https://gitlab.com/example-org/payments-terraform",
            "default_branch": "main",
            "branches": ["main"],
        }
    )
    result = _create(admin)
    assert result["repository"] == {"status": "not_recorded", "reason": "provider_not_supported_yet"}
    assert "only GitHub" in result["warning"]
    # The project is still created: only the repository is not stored.
    assert wiring["engine"].committed is True
    assert wiring["inserted"][0][0] == "payments-uat"


def test_non_github_warning_never_echoes_the_repository_url(admin: Identity) -> None:
    payload = _payload(
        git={
            "provider": "bitbucket",
            "repository_url": "https://bitbucket.org/example-org/secret-looking-repo",
            "default_branch": "main",
        }
    )
    repo, warning = api._record_repository(None, uuid.uuid4(), admin, payload)
    assert repo == {"status": "not_recorded", "reason": "provider_not_supported_yet"}
    assert "secret-looking-repo" not in warning


def test_create_is_refused_without_platform_admin(wiring: dict[str, Any]) -> None:
    with pytest.raises(HTTPException) as refused:
        _create(Identity(user_id=uuid.uuid4(), login="owner", platform_admin=False))
    assert refused.value.status_code == 403
    assert wiring["inserted"] == []
    # The refusal is audited the way the shared project route audits it, and the refused attempt commits.
    denied = [row for row in wiring["recorded"] if row["action"] == "access.denied"]
    assert len(denied) == 1
    assert denied[0]["outcome"] == "denied"
    assert denied[0]["detail"]["permission"] == "create_project"
    assert wiring["engine"].committed is True


# Suggested targets (task 3): pure helper, nothing created.


def test_each_supported_environment_gets_one_suggestion_with_the_region() -> None:
    suggestions, unmapped = wiz.suggest_targets(
        {
            "project": {"name": "Payments"},
            "cloud": {"region": "ap-south-1"},
            "environments": ["uat", "staging", "production"],
        }
    )
    assert [item["key"] for item in suggestions] == ["uat", "staging", "production"]
    assert {item["region_label"] for item in suggestions} == {"ap-south-1"}
    assert suggestions[0] == {
        "key": "uat",
        "label": "Payments uat",
        "environment": "uat",
        "environment_name": "uat",
        "region_label": "ap-south-1",
    }
    assert unmapped == []


def test_dev_maps_to_type_dev_and_other_names_become_custom_with_the_name_kept() -> None:
    """A name that is a type maps to it (dev is the dev type). Any other name is type custom, and the name is kept."""
    suggestions, unmapped = wiz.suggest_targets(
        {"cloud": {"region": "eu-west-1"}, "environments": ["dev", "prod", "uat", "payments-staging-eu"]}
    )
    by_name = {item["environment_name"]: item for item in suggestions}
    assert by_name["dev"]["environment"] == "dev"
    assert by_name["prod"]["environment"] == "custom"
    assert by_name["uat"]["environment"] == "uat"
    assert by_name["payments-staging-eu"]["environment"] == "custom"
    assert by_name["payments-staging-eu"]["key"] == "payments-staging-eu"
    assert unmapped == []


def test_duplicates_blank_and_case_are_normalised() -> None:
    suggestions, unmapped = wiz.suggest_targets(
        {"cloud": {"region": "us-east-1"}, "environments": [" UAT ", "uat", "", "Staging"]}
    )
    assert [item["key"] for item in suggestions] == ["uat", "staging"]
    assert unmapped == []


def test_no_region_or_an_invalid_region_gives_no_suggestions() -> None:
    environments = {"environments": ["uat", "production"]}
    assert wiz.suggest_targets({**environments}) == ([], [])
    assert wiz.suggest_targets({**environments, "cloud": {"region": ""}}) == ([], [])
    assert wiz.suggest_targets({**environments, "cloud": {"region": "not a region"}}) == ([], [])


def test_the_suggestions_are_valid_for_the_targets_api() -> None:
    suggestions, _ = wiz.suggest_targets(
        {
            "project": {"name": "Payments"},
            "cloud": {"region": "ap-south-1"},
            "environments": ["uat", "staging", "production"],
        }
    )
    for item in suggestions:
        # The shape the targets API requires (TargetIn), minus the AWS account label the wizard does not choose.
        target = TargetIn(
            key=item["key"],
            label=item["label"],
            aws_account_label="pending-account",
            environment=item["environment"],
            region_label=item["region_label"],
        )
        assert target.key == item["key"]


def test_supported_environments_match_the_targets_api() -> None:
    allowed = set(TargetIn.model_fields["environment"].annotation.__args__) - {"other"}
    assert set(wiz.TARGET_ENVIRONMENTS) == allowed
