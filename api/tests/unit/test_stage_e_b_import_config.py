"""Stage E.22 import configuration written by the Cursor Agent only (phase 02e). Both tests are strict xfail.

The import-configuration rules module (app/domain/import_config_rules.py) does not exist yet. The D.12 import
eligibility (eligible, locked, unknown) is on main in app/services/inventory.py and is read only here. The tests
import the module inside the test body, so the xfail reason is the missing module.

- T-E22-01: an import block for an item that is not import-eligible is refused.
- T-E22-02: the generated configuration keeps the provider version pinned in the lock file.
"""

from __future__ import annotations

import importlib

import pytest

LOCK_PIN = 'version = "5.100.0"'


@pytest.mark.xfail(strict=True, reason="E.22 not implemented")
def test_t_e22_01_import_block_for_a_non_eligible_item_is_refused() -> None:
    rules = importlib.import_module("app.domain.import_config_rules")
    with pytest.raises(ValueError, match="not import eligible"):
        rules.build_import_block(address="aws_subnet.this", import_status="locked", import_id="subnet-0000test")


@pytest.mark.xfail(strict=True, reason="E.22 not implemented")
def test_t_e22_02_generated_configuration_keeps_the_lock_file_pin() -> None:
    rules = importlib.import_module("app.domain.import_config_rules")
    generated = rules.build_import_block(
        address="aws_subnet.this", import_status="eligible", import_id="subnet-0000test"
    )
    assert LOCK_PIN in generated.provider_text
