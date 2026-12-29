"""M3 and D1-1: an AWS account ID is refused in every string field of every project-admin body, the target key included.

Pure: the body models are validated and the refusal helper is called directly, so no database or route is needed.
The only account ID is the documented placeholder 123456789012.
"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi import HTTPException
from pydantic import BaseModel

from app.routers.project_admin_api import (
    AwsAccountIn,
    MemberAddIn,
    ProjectCreateIn,
    ProjectUpdateIn,
    RepositoryIn,
    StackIn,
    TargetIn,
    _refuse_account_ids,
)

ACCOUNT = "123456789012"
REASON = "Use a reference name, not an AWS account ID."

VALID: dict[type[BaseModel], dict[str, Any]] = {
    ProjectCreateIn: {"slug": "proj-alpha", "name": "Alpha", "description": "Platform project"},
    ProjectUpdateIn: {"name": "Alpha", "description": "Platform project", "policy_label": "standard"},
    MemberAddIn: {"login": "dev-one", "role": "viewer"},
    AwsAccountIn: {"label": "uat-a", "environment": "uat", "account_ref": "acct-uat", "read_role_ref": "sbe-read"},
    RepositoryIn: {"label": "infra", "repo_ref": "acme/infra", "default_branch": "main"},
    TargetIn: {
        "key": "uat-east",
        "label": "UAT east",
        "aws_account_label": "uat-a",
        "environment": "uat",
        "region_label": "us-east-1",
        "branch": "main",
    },
    StackIn: {
        "target_key": "uat-east",
        "source_dir": "stacks/network",
        "repository_label": "infra",
        "state_key_ref": "state-network",
    },
}
# Literal fields (role, environment) accept only their listed values, so they are not replaced.
LITERAL_FIELDS = {"role", "environment"}
CASES = [
    (model, field)
    for model, base in VALID.items()
    for field, value in base.items()
    if isinstance(value, str) and field not in LITERAL_FIELDS
]


def test_valid_bodies_pass_the_check() -> None:
    for model, base in VALID.items():
        _refuse_account_ids(model.model_validate(base))


@pytest.mark.parametrize(("model", "field"), CASES, ids=[f"{m.__name__}.{f}" for m, f in CASES])
def test_an_account_id_in_each_string_field_is_refused(model: type[BaseModel], field: str) -> None:
    body = model.model_validate(VALID[model] | {field: ACCOUNT})
    with pytest.raises(HTTPException) as caught:
        _refuse_account_ids(body)
    assert caught.value.status_code == 400
    assert caught.value.detail == {"field": field, "reason": REASON}
    assert ACCOUNT not in repr(caught.value.detail)


def test_a_twelve_digit_target_key_is_refused() -> None:
    # TARGET_KEY_PATTERN alone admits 12 digits, so the model accepts it and the route must refuse it.
    body = TargetIn.model_validate(VALID[TargetIn] | {"key": ACCOUNT})
    with pytest.raises(HTTPException) as caught:
        _refuse_account_ids(body)
    assert caught.value.detail == {"field": "key", "reason": REASON}


def test_an_account_id_with_separators_is_refused_in_the_name() -> None:
    body = ProjectUpdateIn.model_validate({"name": "1234-5678-9012"})
    with pytest.raises(HTTPException) as caught:
        _refuse_account_ids(body)
    assert caught.value.detail == {"field": "name", "reason": REASON}
