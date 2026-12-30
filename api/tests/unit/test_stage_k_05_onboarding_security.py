"""Stage K, K-5 (onboarding security): unit-tier checks for T-K-11 and T-K-12.

Tests only. No product code is changed here; a failing test goes back to the task that owns the code.

- T-K-10 (every onboarding write refuses a non-admin and a cross-project caller, and audits each refusal) needs the
  database, so it belongs to the database tier. It is not written here.
- T-K-11 (an AWS account ID in any onboarding field is refused, with the dashed and spaced forms, and an ARN) is checked
  on the request models with the same helper the routes run first. It passes on main: the D1 account-ID fix is merged.
  It is not an xfail, because nothing it checks is missing; an xfail here would pass unexpectedly and fail the suite.
- T-K-12 (an AKIA or ASIA key shape is refused in every onboarding text field): both pass. secret_check detects ASIA
  temporary keys, so the earlier strict xfail is gone (master 11: a secret entered into an ordinary field is rejected).

The K-5 gate also names OWN-9 (admin rules). That gate applies to T-K-10, which is outside this module.
"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi import HTTPException
from pydantic import BaseModel

from app.discovery import terraform_source
from app.routers import project_admin_api as api

ACCOUNT_ID_SHAPES = ("123456789012", "1234-5678-9012", "1234 5678 9012", "arn:aws:iam::123456789012:role/stage-k")
# A key-shaped value in the target key pattern: digits and dashes only, so the spaced and ARN forms are not valid keys.
TARGET_KEY_SHAPES = ("123456789012", "1234-5678-9012")

ONBOARDING_MODELS: dict[str, tuple[type[BaseModel], dict[str, Any], tuple[str, ...]]] = {
    "AwsAccountIn": (
        api.AwsAccountIn,
        {"label": "uat-main", "environment": "uat", "account_ref": "uat-account-ref"},
        ("label", "account_ref", "read_role_ref"),
    ),
    "RepositoryIn": (
        api.RepositoryIn,
        {"label": "infra", "repo_ref": "owner/infra"},
        ("label", "repo_ref"),
    ),
    "TargetIn": (
        api.TargetIn,
        {
            "key": "uat-main",
            "label": "UAT",
            "aws_account_label": "uat-main",
            "environment": "uat",
            "region_label": "eu-west-1",
        },
        ("label", "aws_account_label"),
    ),
    "StackIn": (
        api.StackIn,
        {"target_key": "uat-main", "source_dir": "stacks/app"},
        ("repository_label", "state_key_ref", "source_dir"),
    ),
}


def _account_id_cases() -> list[tuple[type[BaseModel], dict[str, Any], str, str]]:
    cases: list[tuple[type[BaseModel], dict[str, Any], str, str]] = []
    for model, base, fields in ONBOARDING_MODELS.values():
        for field in fields:
            for value in ACCOUNT_ID_SHAPES:
                cases.append((model, base, field, value))
    for value in TARGET_KEY_SHAPES:
        cases.append((api.TargetIn, ONBOARDING_MODELS["TargetIn"][1], "key", value))
    return cases


# --- T-K-11: an account ID or ARN in any onboarding field is refused and never echoed ----------------------------


@pytest.mark.parametrize(("model", "base", "field", "value"), _account_id_cases())
def test_stage_k_05_t_k_11_an_account_id_or_arn_in_an_onboarding_field_is_refused_and_not_echoed(
    model: type[BaseModel], base: dict[str, Any], field: str, value: str
) -> None:
    body = model.model_validate({**base, field: value})

    with pytest.raises(HTTPException) as refused:
        api._refuse_account_ids(body)

    assert refused.value.status_code == 400
    assert refused.value.detail["field"] == field
    assert value not in str(refused.value.detail)


# --- T-K-12: an AKIA or ASIA key shape is refused in every onboarding text field ---------------------------------

# The key shapes are split so that no scanner matches the literal text; the value is a placeholder.
AKIA_VALUE = "AKIA" + "FAKEFORTESTONLY1"
ASIA_VALUE = "ASIA" + "FAKEFORTESTONLY1"

# Each onboarding text field with the check the route runs on it (see add_aws_account, add_repository, add_target and
# add_stack in api/app/routers/project_admin_api.py).
SECRET_FIELD_CHECKS = (
    ("label", lambda value: api._refuse_reference(value, "label")),
    ("account_ref", lambda value: api._refuse_reference(value, "account_ref")),
    ("repo_ref", lambda value: api._refuse_reference(value, "repo_ref")),
    ("state_key_ref", lambda value: api._refuse_secret(value, "state_key_ref")),
)


@pytest.mark.parametrize(("field", "check"), SECRET_FIELD_CHECKS, ids=[name for name, _ in SECRET_FIELD_CHECKS])
def test_stage_k_05_t_k_12_an_akia_key_shape_is_refused_in_every_onboarding_text_field(field: str, check: Any) -> None:
    with pytest.raises(HTTPException) as refused:
        check(AKIA_VALUE)

    assert refused.value.status_code == 400
    assert refused.value.detail == {"field": field, "reason": "Value looks like a secret."}
    assert AKIA_VALUE not in str(refused.value.detail)


@pytest.mark.parametrize(("field", "check"), SECRET_FIELD_CHECKS, ids=[name for name, _ in SECRET_FIELD_CHECKS])
def test_stage_k_05_t_k_12_an_asia_temporary_key_shape_is_refused_in_every_onboarding_text_field(
    field: str, check: Any
) -> None:
    with pytest.raises(HTTPException) as refused:
        check(ASIA_VALUE)

    assert refused.value.detail == {"field": field, "reason": "Value looks like a secret."}


@pytest.mark.parametrize(("field", "check"), SECRET_FIELD_CHECKS, ids=[name for name, _ in SECRET_FIELD_CHECKS])
def test_stage_k_05_benign_reference_names_are_still_accepted(field: str, check: Any) -> None:
    for value in ("uat-main", "owner/asia-infra", "states/asia-south/app"):
        check(value)


def test_stage_k_05_discovery_treats_a_temporary_key_shape_as_secret() -> None:
    assert terraform_source._is_secret_like(ASIA_VALUE)
    assert not terraform_source._is_secret_like("asia-south-app")
