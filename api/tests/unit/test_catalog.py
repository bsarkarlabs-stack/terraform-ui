"""Dynamic catalog rules (T1-09 to T1-13; docs/design/dynamic-catalog.md). Uses the pinned snapshot."""

from __future__ import annotations

import copy
from typing import Any

import pytest

from app.registry import catalog_policy
from app.registry.catalog import Catalog, CatalogError, pinned_catalog


def _catalog() -> Catalog:
    return pinned_catalog()


def _snapshot_with(extra: dict[str, Any]) -> Catalog:
    base = copy.deepcopy(_catalog()._resources)  # noqa: SLF001 - test helper reads the snapshot
    base.update(extra)
    return Catalog({"version": catalog_policy.PROVIDER_VERSION, "resources": base})


def test_pinned_snapshot_matches_the_policy_version() -> None:
    assert _catalog().provider_version == catalog_policy.PROVIDER_VERSION


def test_enabled_types_exist_in_the_snapshot_and_are_not_blocked() -> None:
    catalog = _catalog()
    for name in catalog_policy.ENABLED:
        assert catalog.state_of(name) == "enabled", name
    assert not any(name.startswith(catalog_policy.BLOCKED_PREFIXES) for name in catalog_policy.ENABLED)


def test_new_resource_from_a_provider_upgrade_is_discovered_not_requestable() -> None:
    # T1-09: a type the owner has never seen appears as discovered, and a form is refused (403).
    new_type = {
        "aws_brand_new_service": {
            "description": "A new resource type.",
            "arguments": [{"name": "name", "required": True, "type": "string", "description": "Name."}],
            "nested_blocks": [],
        }
    }
    catalog = _snapshot_with(new_type)
    assert catalog.state_of("aws_brand_new_service") == "discovered"
    assert any(i.resource_type == "aws_brand_new_service" for i in catalog.items("discovered"))
    with pytest.raises(CatalogError) as refused:
        catalog.form("aws_brand_new_service")
    assert refused.value.status == 403


def test_blocked_prefix_wins_even_if_someone_enables_it(monkeypatch: pytest.MonkeyPatch) -> None:
    # T1-10: IAM and KMS are never offered, even if they are added to ENABLED by mistake.
    monkeypatch.setattr(catalog_policy, "ENABLED", frozenset({"aws_iam_role", "aws_kms_key"}))
    catalog = _catalog()
    assert catalog.state_of("aws_iam_role") == "blocked"
    assert catalog.state_of("aws_kms_key") == "blocked"
    with pytest.raises(CatalogError) as refused:
        catalog.form("aws_iam_role")
    assert refused.value.status == 403


def test_enabled_form_offers_the_configured_fields_and_no_blocks() -> None:
    # T1-11: EC2 form has the arguments the owner chose; nested blocks are not offered yet.
    form = _catalog().form("aws_instance")
    names = [f["name"] for f in form["fields"]]
    assert {"ami", "instance_type", "subnet_id"} <= set(names)
    assert all(f["kind"] in {"text", "number", "bool"} for f in form["fields"])
    assert form["provider_version"] == catalog_policy.PROVIDER_VERSION


def test_eks_cluster_form_has_its_required_fields() -> None:
    form = _catalog().form("aws_eks_cluster")
    required = {f["name"] for f in form["fields"] if f["required"]}
    assert required == {"name", "role_arn"}


def test_unknown_or_malformed_type_is_404() -> None:
    # T1-12: no path tricks and no guessing: unknown and malformed types both give 404.
    catalog = _catalog()
    for bad in ("aws_does_not_exist", "aws_x; rm -rf /", "../aws_instance", "AWS_INSTANCE", ""):
        with pytest.raises(CatalogError) as refused:
            catalog.form(bad)
        assert refused.value.status == 404, bad


def test_descriptions_are_plain_text_and_short() -> None:
    # T1-13: provider Markdown is stripped at build time; the web shows text only.
    for resource in _catalog()._resources.values():  # noqa: SLF001
        text = resource["description"]
        assert len(text) <= 240
        assert "```" not in text and "](" not in text
        for arg in resource["arguments"]:
            assert len(arg["description"]) <= 240
            assert "```" not in arg["description"]


def test_list_by_state_partitions_the_catalog() -> None:
    catalog = _catalog()
    total = len(catalog.items())
    parts = sum(len(catalog.items(state)) for state in ("discovered", "enabled", "blocked"))
    assert parts == total
    assert {i.resource_type for i in catalog.items("enabled")} == set(catalog_policy.ENABLED)


def test_provider_upgrade_adds_discovered_items_and_changes_no_enabled_item() -> None:
    # T1-13: a snapshot with more resources only adds discovered items; enabled and blocked stay as they were.
    before = _catalog()
    extra = {
        "aws_another_new_thing": {
            "description": "",
            "arguments": [{"name": "name", "required": True, "type": "string", "description": ""}],
            "nested_blocks": [],
        }
    }
    after = _snapshot_with(extra)
    for item in before.items():
        assert after.state_of(item.resource_type) == item.state, item.resource_type
    assert after.state_of("aws_another_new_thing") == "discovered"
