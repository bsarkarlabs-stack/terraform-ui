"""Environment TYPE and NAME (Task 1, migration 0037): type mapping, legacy "other", policy keys, the target and account
inputs, the target-to-account match, the wizard suggestions and the migration chain. Host tests only: no database."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from pydantic import ValidationError

from app.db import schema
from app.discovery.config import AwsAccountConnectionDetail, ConnectionDetailError
from app.domain import env_config_validation as validation
from app.domain import environment_types as env
from app.routers.project_admin_api import TargetIn
from app.services import project_wizard as wiz
from app.services.stack_admin import check_target_matches_account_environment

API = Path(__file__).resolve().parents[2]
MIGRATION = API / "migrations" / "versions" / "0037_environment_types.py"
TARGET_BASE = {
    "key": "payments-dev",
    "label": "Payments dev",
    "aws_account_label": "dev-account",
    "region_label": "ap-south-1",
}


# Type mapping


@pytest.mark.parametrize("value", ["dev", "qa", "staging", "uat", "production", "custom"])
def test_each_type_maps_to_itself(value: str) -> None:
    assert env.environment_type(value) == value


def test_legacy_other_reads_as_custom_and_is_stored_as_custom() -> None:
    assert env.environment_type("other") == "custom"
    assert env.normalise_for_storage("other") == "custom"


@pytest.mark.parametrize("value", ["sandbox", "Dev", "", "prod", "payments-staging-eu"])
def test_unknown_values_are_refused_with_a_generic_reason(value: str) -> None:
    with pytest.raises(env.UnknownEnvironmentError) as refused:
        env.environment_type(value)
    assert str(refused.value) == "unknown environment type"


def test_the_stored_list_is_the_types_plus_the_legacy_value() -> None:
    assert env.STORED_ENVIRONMENTS == ("dev", "qa", "staging", "uat", "production", "custom", "other")


# Policy keys: only the production type gets the production gate


def test_production_keeps_the_production_gate() -> None:
    assert env.gate_key("production") == env.GATE_PRODUCTION


@pytest.mark.parametrize("value", ["dev", "qa", "staging", "uat", "custom", "other"])
def test_non_production_types_never_inherit_the_production_gate(value: str) -> None:
    assert env.gate_key(value) == env.GATE_STANDARD


def test_same_type_treats_legacy_other_as_custom() -> None:
    assert env.same_type("other", "custom")
    assert env.same_type("dev", "dev")
    assert not env.same_type("uat", "production")
    assert not env.same_type("dev", "qa")


# Stored columns and validators accept the types and keep the legacy value


def test_schema_enumeration_is_the_stored_list() -> None:
    assert schema.ENVIRONMENTS == env.STORED_ENVIRONMENTS


def test_env_config_validation_accepts_every_type_and_the_legacy_value() -> None:
    assert validation.ENVIRONMENTS == env.STORED_ENVIRONMENTS


def test_target_input_accepts_the_types_and_legacy_other_and_refuses_the_rest() -> None:
    for value in ("dev", "qa", "staging", "uat", "production", "custom", "other"):
        assert TargetIn(environment=value, **TARGET_BASE).environment == value
    with pytest.raises(ValidationError):
        TargetIn(environment="sandbox", **TARGET_BASE)


def test_target_environment_name_defaults_to_none_and_is_length_limited() -> None:
    assert TargetIn(environment="dev", **TARGET_BASE).environment_name is None
    named = TargetIn(environment="custom", environment_name="payments-staging-eu", **TARGET_BASE)
    assert named.environment_name == "payments-staging-eu"
    with pytest.raises(ValidationError):
        TargetIn(environment="custom", environment_name="x" * 65, **TARGET_BASE)


def test_account_connection_stores_the_type_and_accepts_dev_and_qa() -> None:
    for value in ("dev", "qa"):
        detail = AwsAccountConnectionDetail.create(read_role_ref=None, region_label="ap-south-1", environment=value)
        assert detail.environment == value
    legacy = AwsAccountConnectionDetail.create(read_role_ref=None, region_label="ap-south-1", environment="other")
    assert legacy.environment == "custom"
    with pytest.raises(ConnectionDetailError):
        AwsAccountConnectionDetail.create(read_role_ref=None, region_label="ap-south-1", environment="sandbox")


# Target to account match (D-031), by type


def test_a_dev_target_needs_a_dev_account_and_a_legacy_other_target_matches_a_custom_account() -> None:
    check_target_matches_account_environment("dev", "dev")
    check_target_matches_account_environment("other", "custom")
    with pytest.raises(ConnectionDetailError):
        check_target_matches_account_environment("dev", "uat")
    with pytest.raises(ConnectionDetailError):
        check_target_matches_account_environment("production", "staging")


# Wizard suggestions: types, names, region gate (decision: dev maps to type dev; empty until a region is chosen)


def test_each_environment_type_name_becomes_that_type_with_the_region() -> None:
    suggestions, unmapped = wiz.suggest_targets(
        {
            "project": {"name": "Payments"},
            "cloud": {"region": "ap-south-1"},
            "environments": ["dev", "qa", "staging", "uat", "production"],
        }
    )
    assert [item["environment"] for item in suggestions] == ["dev", "qa", "staging", "uat", "production"]
    assert [item["key"] for item in suggestions] == ["dev", "qa", "staging", "uat", "production"]
    assert {item["region_label"] for item in suggestions} == {"ap-south-1"}
    assert suggestions[0] == {
        "key": "dev",
        "label": "Payments dev",
        "environment": "dev",
        "environment_name": "dev",
        "region_label": "ap-south-1",
    }
    assert unmapped == []


def test_a_customer_name_becomes_a_custom_type_and_keeps_its_name() -> None:
    suggestions, _ = wiz.suggest_targets(
        {"cloud": {"region": "eu-west-1"}, "environments": ["payments-staging-eu", "Sandbox 2"]}
    )
    assert suggestions[0]["environment"] == "custom"
    assert suggestions[0]["environment_name"] == "payments-staging-eu"
    assert suggestions[0]["key"] == "payments-staging-eu"
    assert suggestions[1]["key"] == "sandbox-2"
    assert suggestions[1]["environment"] == "custom"
    assert suggestions[1]["environment_name"] == "Sandbox 2"


def test_duplicates_blank_and_case_are_normalised_and_keys_stay_unique() -> None:
    suggestions, _ = wiz.suggest_targets(
        {"cloud": {"region": "us-east-1"}, "environments": [" UAT ", "uat", "", "Payments!", "payments-"]}
    )
    assert [item["environment"] for item in suggestions] == ["uat", "custom", "custom"]
    keys = [item["key"] for item in suggestions]
    assert len(keys) == len(set(keys))


def test_no_region_or_an_invalid_region_gives_no_suggestions() -> None:
    environments = {"environments": ["uat", "production"]}
    assert wiz.suggest_targets({**environments}) == ([], [])
    assert wiz.suggest_targets({**environments, "cloud": {"region": ""}}) == ([], [])
    assert wiz.suggest_targets({**environments, "cloud": {"region": "not a region"}}) == ([], [])


def test_a_name_with_an_account_id_gets_no_suggestion() -> None:
    suggestions, _ = wiz.suggest_targets({"cloud": {"region": "ap-south-1"}, "environments": ["123456789012", "uat"]})
    assert [item["environment"] for item in suggestions] == ["uat"]


def test_the_suggestions_are_valid_for_the_targets_api() -> None:
    suggestions, _ = wiz.suggest_targets(
        {
            "project": {"name": "Payments"},
            "cloud": {"region": "ap-south-1"},
            "environments": ["dev", "payments-staging-eu"],
        }
    )
    for item in suggestions:
        target = TargetIn(
            key=item["key"],
            label=item["label"],
            aws_account_label="pending-account",
            environment=item["environment"],
            environment_name=item["environment_name"],
            region_label=item["region_label"],
        )
        assert target.key == item["key"]


def test_wizard_target_environments_are_the_types() -> None:
    assert wiz.TARGET_ENVIRONMENTS == ("dev", "qa", "staging", "uat", "production", "custom")


# Migration chain (0037 on 0036, single head)


def _load_migration():
    spec = importlib.util.spec_from_file_location("migration_0037", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_migration_0037_chains_on_0036_and_the_chain_has_one_head() -> None:
    module = _load_migration()
    assert module.revision == "0037_environment_types"
    assert module.down_revision == "0036_project_workspace_mode"
    cfg = Config(str(API / "alembic.ini"))
    cfg.set_main_option("script_location", str(API / "migrations"))
    # The head moves with each later migration; the chain check above is what this test pins.
    script = ScriptDirectory.from_config(cfg)
    assert len(script.get_heads()) == 1
    assert "0037_environment_types" in [rev.revision for rev in script.walk_revisions()]


def test_migration_constraints_match_the_stored_list() -> None:
    module = _load_migration()
    assert set(module.NEW_VALUES) == set(env.STORED_ENVIRONMENTS)
    assert set(module.OLD_VALUES) == {"uat", "staging", "production", "other"}
    assert module._in_list(module.NEW_VALUES) == (
        "environment IN ('dev', 'qa', 'staging', 'uat', 'production', 'custom', 'other')"
    )


def test_migration_adds_the_name_column_backfills_it_from_the_key_and_keeps_it_nullable() -> None:
    text = MIGRATION.read_text(encoding="utf-8")
    assert 'op.add_column("targets", sa.Column("environment_name", sa.String(length=64), nullable=True))' in text
    assert "UPDATE targets SET environment_name = key WHERE environment_name IS NULL" in text
    assert "nullable=False" not in text


def test_migration_downgrade_maps_new_types_back_before_restoring_the_old_constraints() -> None:
    downgrade = MIGRATION.read_text(encoding="utf-8").split("def downgrade()", 1)[1]
    assert downgrade.index("UPDATE targets SET environment = 'other'") < downgrade.index(
        'create_check_constraint("ck_targets_environment"'
    )
    assert 'op.drop_column("targets", "environment_name")' in downgrade


def test_the_schema_name_column_is_nullable_to_match_the_migration() -> None:
    assert schema.targets.c.environment_name.nullable is True
