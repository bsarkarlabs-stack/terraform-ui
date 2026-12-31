"""D03 (GAP-27): network consumers read VPC facts only through the target-scoped adapter.

The fixture module (app/registry/mock_data.py) stays as the non-production fallback. Only the scoped adapter
(app/registry/network_facts.py) may import it. Consumers must pass the real app environment to that adapter.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.registry import target_vpc

API = Path(__file__).resolve().parents[2]
FIXTURE = "app.registry.mock_data"
CONSUMERS = ("app/routers/subnets.py", "app/services/resource_rules.py", "app/routers/inventory_api.py")


def _source(rel: str) -> str:
    return (API / rel).read_text(encoding="utf-8")


@pytest.mark.parametrize("rel", CONSUMERS)
def test_consumer_does_not_import_the_fixture_module(rel: str) -> None:
    assert FIXTURE not in _source(rel)


def test_fixture_module_is_imported_only_by_the_scoped_adapter() -> None:
    importers = sorted(
        str(path.relative_to(API)).replace("\\", "/")
        for path in (API / "app").rglob("*.py")
        if FIXTURE in path.read_text(encoding="utf-8")
    )
    assert importers == ["app/registry/network_facts.py"]


def test_vpc_shape_lives_outside_the_fixture_module() -> None:
    assert target_vpc.TargetVpc.__module__ == "app.registry.target_vpc"


@pytest.mark.parametrize("env", ["local", "test", "production"])
def test_rules_pass_the_real_app_env_to_the_scoped_adapter(monkeypatch: pytest.MonkeyPatch, env: str) -> None:
    # Imported here: the rules module pulls in the regex package, which this host policy blocks at import time.
    from app.services import resource_rules

    seen: list[str] = []

    def recorder(conn: Any, ctx: Any, target_id: Any, target_key: str, app_env: str) -> list[Any]:
        seen.append(app_env)
        return []

    monkeypatch.setenv("APP_ENV", env)
    monkeypatch.setattr(resource_rules, "target_vpcs", recorder)
    try:
        resource_rules.check_resource_rules(
            object(),  # type: ignore[arg-type]
            project_id=uuid4(),
            target_id=uuid4(),
            target_key="unified-uat",
            operation="create",
            resource_type="aws_subnet",
            configuration={"vpc_id": "vpc-none", "cidr_block": "10.10.9.0/24"},
        )
    except HTTPException:
        pass  # production refuses an unknown VPC; the adapter call is what this test checks
    assert seen == [env]
