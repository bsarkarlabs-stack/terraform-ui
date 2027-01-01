"""Create Project wizard rules (app/services/project_wizard.py): a complete draft passes, and each rule refuses its
bad input with the field named. Host tests; no database, no network, no Git provider."""

from __future__ import annotations

import copy

import pytest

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


def _valid() -> dict:
    return {
        "project": {
            "slug": "payments-uat",
            "name": "Payments UAT",
            "description": "Optional text",
            "tags": dict(TAGS),
            "custom_tags": [{"key": "Team", "value": "payments"}],
        },
        "git": {
            "provider": "github",
            "repository_url": "https://github.com/example-org/payments-terraform",
            "default_branch": "main",
            "branches": ["main", "uat"],
        },
        "terraform": {"directory": "envs/uat", "modules_directory": "modules"},
    }


def _fields(issues: list[wiz.Issue]) -> set[str]:
    return {issue.field for issue in issues}


def test_complete_draft_passes_every_validated_step() -> None:
    payload = _valid()
    assert wiz.blocking_issues(payload) == []
    report = wiz.validate_draft(payload)
    assert [report[s]["status"] for s in (1, 2, 5, 7)] == ["valid", "valid", "valid", "valid"]
    assert all(report[s]["status"] == "not_validated" for s in (3, 4, 6, 8, 9))


def test_each_mandatory_tag_is_required() -> None:
    for tag in wiz.DEFAULT_MANDATORY_TAGS:
        payload = _valid()
        payload["project"]["tags"][tag] = "   "
        assert f"project.tags.{tag}" in _fields(wiz.validate_project(payload)), tag


def test_fixed_tag_values_are_checked() -> None:
    payload = _valid()
    payload["project"]["tags"]["Environment"] = "qa"
    payload["project"]["tags"]["Criticality"] = "severe"
    payload["project"]["tags"]["DataClassification"] = "secret"
    found = _fields(wiz.validate_project(payload))
    assert {"project.tags.Environment", "project.tags.Criticality", "project.tags.DataClassification"} <= found


def test_account_id_and_secret_like_tags_are_refused() -> None:
    payload = _valid()
    payload["project"]["tags"]["CostCenter"] = "123456789012"
    assert "project.tags.CostCenter" in _fields(wiz.validate_project(payload))


def test_bad_slug_and_name_are_named() -> None:
    payload = _valid()
    payload["project"]["slug"] = "Payments UAT"
    payload["project"]["name"] = ""
    found = _fields(wiz.validate_project(payload))
    assert {"project.slug", "project.name"} <= found


def test_custom_tags_reject_duplicates_of_mandatory_tags() -> None:
    payload = _valid()
    payload["project"]["custom_tags"] = [{"key": "Owner", "value": "x"}, {"key": "1bad", "value": "y"}]
    found = _fields(wiz.validate_project(payload))
    assert {"project.custom_tags.0", "project.custom_tags.1"} <= found


def test_too_many_custom_tags_is_refused() -> None:
    payload = _valid()
    payload["project"]["custom_tags"] = [{"key": f"K{i}", "value": "v"} for i in range(wiz.MAX_CUSTOM_TAGS + 1)]
    assert "project.custom_tags" in _fields(wiz.validate_project(payload))


@pytest.mark.parametrize(
    "url, field_hint",
    [
        ("http://github.com/example-org/repo", "https"),
        ("https://user:token@github.com/example-org/repo", "credentials"),
        ("https://github.com/example-org/repo?x=1", "query"),
        ("https://gitlab.com/example-org/repo", "must be on github.com"),
        ("https://github.com/example-org", "owner/repository"),
        ("https://github.com/example org/repo", "spaces"),
    ],
)
def test_repository_url_rules(url: str, field_hint: str) -> None:
    payload = _valid()
    payload["git"]["repository_url"] = url
    issues = wiz.validate_git(payload)
    assert any(i.field == "git.repository_url" and field_hint in i.message for i in issues), issues


def test_azure_devops_needs_the_git_path_form() -> None:
    payload = _valid()
    payload["git"] = {
        "provider": "azure_devops",
        "repository_url": "https://dev.azure.com/org/proj/repo",
        "default_branch": "main",
    }
    assert any("_git" in i.message for i in wiz.validate_git(payload))
    payload["git"]["repository_url"] = "https://dev.azure.com/org/proj/_git/repo"
    assert wiz.validate_git(payload) == []


@pytest.mark.parametrize("branch", ["../etc", "-x", "/main", "a..b", "bad branch", ""])
def test_branch_names_are_checked(branch: str) -> None:
    payload = _valid()
    payload["git"]["default_branch"] = branch
    assert "git.default_branch" in _fields(wiz.validate_git(payload))


@pytest.mark.parametrize("path", ["/abs/path", "envs/../secrets", "a//b", "C:\\x"])
def test_terraform_directory_must_be_relative_inside_the_repository(path: str) -> None:
    payload = _valid()
    payload["terraform"]["directory"] = path
    assert "terraform.directory" in _fields(wiz.validate_terraform(payload))


def test_root_directory_is_allowed() -> None:
    payload = _valid()
    payload["terraform"]["directory"] = "."
    assert wiz.validate_terraform(payload) == []


def test_invalid_step_blocks_creation_but_not_saving() -> None:
    payload = copy.deepcopy(_valid())
    payload["project"]["tags"]["Owner"] = ""
    assert wiz.blocking_issues(payload)  # create refuses
    report = wiz.validate_draft(payload)
    assert report[1]["status"] == "invalid"  # save still stores; the step says what is missing


def test_mandatory_tag_list_can_be_configured_per_installation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SBE_MANDATORY_TAGS", "Project, Owner")
    assert wiz.mandatory_tags() == ("Project", "Owner")
    payload = _valid()
    assert wiz.validate_project(payload) == []  # Application etc. are no longer mandatory here
    monkeypatch.setenv("SBE_MANDATORY_TAGS", "Bad Name,Owner")
    with pytest.raises(ValueError):
        wiz.mandatory_tags()


def test_no_terraform_text_is_produced() -> None:
    # The wizard stores tag policy as data. It never renders HCL: Cursor writes Terraform (platform rule).
    report = wiz.validate_draft(_valid())
    assert "locals" not in str(report) and "default_tags" not in str(report)


def test_wizard_meta_follows_the_configured_mandatory_tags(monkeypatch):
    # The form reads its tag list from this route, so it must match the server rule (SBE_MANDATORY_TAGS).
    from app.routers.project_drafts_api import wizard_meta

    monkeypatch.setenv("SBE_MANDATORY_TAGS", "Project,Owner,CostCenter")
    meta = wizard_meta(identity=None)
    assert meta["mandatory_tags"] == ["Project", "Owner", "CostCenter"]
    assert meta["fixed_values"]["Environment"] == ["dev", "uat", "staging", "production"]
    assert [s["step"] for s in meta["steps"]] == list(range(1, 10))
    assert {s["step"] for s in meta["steps"] if s["validated"]} == {1, 2, 5, 7}


def test_secret_shaped_text_is_found_in_any_saved_step_and_never_echoed() -> None:
    # Steps that only store answers are checked on save too. The reported path names the field, not the value.
    payload = _valid()
    payload["cloud"] = {"account_label": "password=wizard-test-123"}
    payload["team"] = {"admins": ["alice", "ghp_" + "a" * 24]}
    found = wiz.refused_text_path(payload)
    assert found in {"cloud.account_label", "team.admins.1"}
    assert "wizard-test-123" not in str(found)


def test_ordinary_saved_text_is_not_refused() -> None:
    payload = _valid()
    payload["cloud"] = {"account_label": "Sandbox account", "region": "us-east-1"}
    payload["environments"] = ["dev", "uat", "production"]
    payload["team"] = {"admins": ["platform-lead", "ledger-owner"]}
    assert wiz.refused_text_path(payload) is None
    assert wiz.refused_text_path({}) is None


def test_source_name_must_be_a_registry_key_not_a_path() -> None:
    """The wizard stores a registry name only. Anything path-like is refused, so no path ever reaches the draft."""
    from app.services.project_wizard import validate_git

    base = {"git": {"provider": "github", "repository_url": "https://github.com/acme/infra", "default_branch": "main"}}
    assert validate_git(base) == []
    assert validate_git({"git": {**base["git"], "source_name": "dummy-tf"}}) == []
    for bad in ("/srv/linked/dummy-tf", "../etc", "C:\\repos", "a b", "-x", "Dummy_TF", "x" * 64):
        issues = validate_git({"git": {**base["git"], "source_name": bad}})
        assert [issue.field for issue in issues] == ["git.source_name"], bad


def test_each_wizard_route_is_bound_to_its_own_handler() -> None:
    """A decorator left above a helper binds the route to that helper (this shipped once: the create route answered
    400 'url required'). Each wizard route must resolve to the handler named after its path."""
    from app.routers import project_drafts_api as api

    bound = {
        (next(iter(route.methods - {"HEAD"})), route.path): route.endpoint.__name__
        for route in api.router.routes
        if getattr(route, "methods", None)
    }
    assert bound[("POST", "/api/v1/project-drafts/{draft_id}/create")] == "create"
    assert bound[("POST", "/api/v1/project-drafts/{draft_id}/validate")] == "validate"
    assert bound[("GET", "/api/v1/project-drafts/source-names")] == "wizard_source_names"


def test_team_admins_accept_logins_and_email_addresses() -> None:
    payload = _valid()
    payload["team"] = {"admins": ["platform-lead", "ledger.owner@example.com"]}
    assert wiz.validate_team(payload) == []
    assert wiz.validate_draft(payload)[7]["status"] == "valid"


def test_team_admin_entry_must_be_a_login_or_an_email() -> None:
    for bad in ["has space", "a@b", "x" * 65, "alice!", "@example.com"]:
        payload = _valid()
        payload["team"] = {"admins": [bad]}
        assert "team.admins.0" in _fields(wiz.validate_team(payload)), bad


def test_team_admins_refuse_a_secret_or_an_account_number_without_echoing_it() -> None:
    payload = _valid()
    payload["team"] = {"admins": ["ghp_" + "a" * 24]}
    issues = wiz.validate_team(payload)
    assert "team.admins.0" in _fields(issues)
    assert "ghp_" not in str(issues[0].as_dict())
    payload["team"] = {"admins": ["123456789012"]}
    assert "team.admins.0" in _fields(wiz.validate_team(payload))


def test_team_admins_are_limited_in_number_and_unique() -> None:
    payload = _valid()
    payload["team"] = {"admins": [f"user{i}" for i in range(wiz.MAX_ADMINS + 1)]}
    assert "team.admins" in _fields(wiz.validate_team(payload))
    payload["team"] = {"admins": ["alice", "Alice"]}
    assert "team.admins.1" in _fields(wiz.validate_team(payload))


def test_a_bad_team_admin_blocks_creation_and_an_absent_team_does_not() -> None:
    payload = _valid()
    payload["team"] = {"admins": ["bad entry"]}
    assert "team.admins.0" in _fields(wiz.blocking_issues(payload))
    assert wiz.blocking_issues(_valid()) == []
    payload["team"] = {"admins": []}
    assert wiz.blocking_issues(payload) == []
