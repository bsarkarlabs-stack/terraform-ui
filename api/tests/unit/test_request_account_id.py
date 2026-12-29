"""M3: an AWS account ID is refused in every string field of a request: target key, resource type, summary and
configuration, with mapping keys and nested values included. Pure: no database, no route.

The only account ID used here is the documented placeholder 123456789012. No real account appears in this file.
"""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from app.services.requests_db import ACCOUNT_ID_REFUSAL, check_account_ids, check_summary, contains_account_id

ACCOUNT = "123456789012"
AKIA_SHAPED = "AKIA" + "X" * 16  # built at run time, so no key-shaped literal sits in the source


def test_plain_values_pass() -> None:
    assert contains_account_id("subnet-a") is False
    assert contains_account_id({"cidr": "10.0.1.0/24", "count": 3, "enabled": True}) is False
    assert contains_account_id(None) is False
    assert contains_account_id(3) is False


@pytest.mark.parametrize("text", [ACCOUNT, f"acct-{ACCOUNT}", "1234-5678-9012", "1234 5678 9012", f"x_{ACCOUNT}_y"])
def test_a_twelve_digit_run_in_a_string_is_found(text: str) -> None:
    assert contains_account_id(text) is True


@pytest.mark.parametrize("text", ["12345678901", "1234567890123", "abc-12345678901", "v1.2.3.4.5.6.7.8.9.0.1.2"])
def test_other_digit_runs_pass(text: str) -> None:
    assert contains_account_id(text) is False


def test_an_account_id_nested_in_a_mapping_or_a_list_is_found() -> None:
    assert contains_account_id({"a": {"b": ["x", {"c": ACCOUNT}]}}) is True
    assert contains_account_id(("ok", [ACCOUNT])) is True


def test_an_account_id_used_as_a_mapping_key_is_found() -> None:
    assert contains_account_id({ACCOUNT: "value"}) is True
    assert contains_account_id({"outer": {ACCOUNT: 1}}) is True


@pytest.mark.parametrize(
    "fields",
    [
        {"target_key": ACCOUNT, "resource_type": "aws_subnet", "summary": "Subnet", "configuration": {}},
        {"target_key": "uat-east", "resource_type": f"aws_subnet_{ACCOUNT}", "summary": "Subnet", "configuration": {}},
        {
            "target_key": "uat-east",
            "resource_type": "aws_subnet",
            "summary": f"Subnet in {ACCOUNT}",
            "configuration": {},
        },
        {
            "target_key": "uat-east",
            "resource_type": "aws_subnet",
            "summary": "Subnet",
            "configuration": {"vpc": ACCOUNT},
        },
        {
            "target_key": "uat-east",
            "resource_type": "aws_subnet",
            "summary": "Subnet",
            "configuration": {"options": {"vpc": {"id": ACCOUNT}}},
        },
        {
            "target_key": "uat-east",
            "resource_type": "aws_subnet",
            "summary": "Subnet",
            "configuration": {"tags": ["web", ACCOUNT]},
        },
        {"target_key": "uat-east", "resource_type": "aws_subnet", "summary": "Subnet", "configuration": {ACCOUNT: 1}},
    ],
    ids=[
        "target_key",
        "resource_type",
        "summary",
        "configuration-value",
        "configuration-nested",
        "configuration-list",
        "configuration-key",
    ],
)
def test_an_account_id_in_any_request_field_is_refused(fields: dict[str, object]) -> None:
    with pytest.raises(HTTPException) as caught:
        check_account_ids(fields["target_key"], fields["resource_type"], fields["summary"], fields["configuration"])
    assert caught.value.status_code == 400
    assert caught.value.detail == ACCOUNT_ID_REFUSAL
    assert ACCOUNT not in repr(caught.value.detail)  # the refusal never echoes the value


def test_clean_request_fields_pass() -> None:
    check_account_ids("uat-east", "aws_subnet", "Subnet for the web tier", {"vpc": "vpc-ref", "tags": ["web"]})


def test_a_summary_with_a_secret_value_is_refused() -> None:
    with pytest.raises(HTTPException) as caught:
        check_summary(f"Subnet, key {AKIA_SHAPED}")
    assert caught.value.status_code == 400
    assert AKIA_SHAPED not in repr(caught.value.detail)


def test_a_plain_summary_passes_the_secret_rule() -> None:
    check_summary("Add a token-less subnet for the web tier")
