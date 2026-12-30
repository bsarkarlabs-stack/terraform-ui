"""Stage E.22 import eligibility and lock-file pin on a Cursor-submitted diff (phase 02e).

Cursor alone writes Terraform. The platform does not build import blocks. D.12 import eligibility
(eligible, locked, unknown) is decided in app/services/inventory.py; resolve_import_item refuses
when the item is not eligible. A Cursor-submitted diff cannot add, change or delete
.terraform.lock.hcl (F.1 check_stack_files). The lock file must keep the pinned provider version
(F.7 check_lock_content).

- T-E22-01: a locked or otherwise non-eligible item is refused on the import path.
- T-E22-02: a Cursor-submitted configuration/diff must keep the lock-file pin; a lock change is refused.
"""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import Any

import pytest

from app.auth.identity import Identity
from app.auth.rbac import ProjectContext
from app.domain.iac_static_checks import ChangedFile, check_stack_files
from app.domain.trusted_sources import (
    AWS_PROVIDER_SOURCE,
    PinnedProvider,
    RefusalReason,
    check_lock_content,
)
from app.services import inventory
from app.services.inventory import ModifyReferenceError, import_eligibility, resolve_import_item
from app.services.validation import PINNED_PROVIDER

STACK = "stacks/uat/network"
LOCK_PIN = "5.100.0"
LOCK_PATH = f"{STACK}/.terraform.lock.hcl"
PROJECT_ID = uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
TARGET_ID = uuid.UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb")
ITEM_ID = uuid.UUID("cccccccc-cccc-cccc-cccc-cccccccccccc")
USER_ID = uuid.UUID("dddddddd-dddd-dddd-dddd-dddddddddddd")
CTX = ProjectContext(PROJECT_ID, "proj-e22", Identity(USER_ID, "requester-e22"), "requester")


class _TargetConn:
    """Returns the item's target id for the visibility lookup in resolve_import_item."""

    def execute(self, _query: object) -> SimpleNamespace:
        return SimpleNamespace(scalar_one_or_none=lambda: TARGET_ID)


def _item(*, ownership: str, stack: str | None) -> dict[str, Any]:
    return {
        "id": ITEM_ID,
        "resource_type": "subnet",
        "identifier": "subnet-0000test",
        "ownership_status": ownership,
        "stack": stack,
        "source_status": "ok",
    }


def _lock(version: str) -> str:
    return (
        f'provider "{AWS_PROVIDER_SOURCE}" {{\n'
        f'  version     = "{version}"\n'
        '  constraints = "~> 5.100"\n'
        "  hashes = [\n"
        '    "h1:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=",\n'
        "  ]\n"
        "}\n"
    )


@pytest.mark.parametrize(
    ("ownership", "stack", "status", "reason"),
    [
        ("managed", "stacks/network", "locked", "already_managed"),
        ("unmanaged", "stacks/network", "locked", "terraform_defined"),
        ("unknown", None, "unknown", "ownership_unclear"),
    ],
    ids=["locked-already-managed", "locked-terraform-defined", "unknown-ownership"],
)
def test_t_e22_01_import_of_a_non_eligible_item_is_refused(
    monkeypatch: pytest.MonkeyPatch,
    ownership: str,
    stack: str | None,
    status: str,
    reason: str,
) -> None:
    item = _item(ownership=ownership, stack=stack)
    monkeypatch.setattr(inventory, "get_item", lambda _conn, _ctx, _item_id: item)
    conn = _TargetConn()

    eligibility = import_eligibility(conn, CTX, ITEM_ID)  # type: ignore[arg-type]
    assert eligibility is not None
    assert eligibility.status == status
    assert eligibility.reason == reason

    with pytest.raises(ModifyReferenceError) as refused:
        resolve_import_item(
            conn,  # type: ignore[arg-type]
            CTX,
            TARGET_ID,
            "aws_subnet",
            ITEM_ID,
            stack=STACK,
            terraform_address="aws_subnet.this",
        )
    assert refused.value.code == "not_importable"


@pytest.mark.parametrize("text", ["", "# changed\n"], ids=["deleted-or-empty", "added-or-modified"])
def test_t_e22_02_cursor_submitted_diff_keeps_the_lock_file_pin(text: str) -> None:
    findings = check_stack_files(STACK, [ChangedFile(LOCK_PATH, text)])
    assert [finding.path for finding in findings if finding.rule == "lock-file"] == [LOCK_PATH]

    pinned = PinnedProvider(version=LOCK_PIN)
    assert pinned.version == PINNED_PROVIDER.version
    assert check_lock_content(_lock(LOCK_PIN), pinned).allowed
    refused = check_lock_content(_lock("5.99.0"), pinned)
    assert RefusalReason.LOCK_VERSION_MISMATCH in [item.reason for item in refused.refusals]
