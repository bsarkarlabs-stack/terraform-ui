"""B13: the revoke reason gets the same reference check as the project labels, before any database work.

The reason is stored (revoked_reason) and audited, so an account ID, an ARN or a secret-looking value is refused with
the shared 400 detail. The refusal never echoes the value.
"""

from __future__ import annotations

import uuid

import pytest
from fastapi import HTTPException

from app.routers.agent_enrollments_api import RevokeIn, revoke_agent_session
from app.routers.project_admin_api import _refuse_reference

REFUSED_REASONS = [
    "rotated after review 999999999999",  # placeholder digits, not an account ID
    "account 9999 9999 9999 was used",
    "arn:test-only-reference",  # placeholder, marks an ARN-shaped value
    "leaked key " + "AKIA" + "FAKEFORTESTONLY1",  # placeholder in the access-key shape, split so no scanner matches it
]


@pytest.mark.parametrize("reason", REFUSED_REASONS)
def test_b13_revoke_reason_with_an_account_id_an_arn_or_a_secret_is_refused(reason: str) -> None:
    body = RevokeIn(reason=reason)
    with pytest.raises(HTTPException) as refused:
        # The refusal happens before the request, the context and the database are used, so they are not needed here.
        revoke_agent_session(uuid.uuid4(), body, request=None, ctx=None)  # type: ignore[arg-type]
    assert refused.value.status_code == 400
    assert refused.value.detail["field"] == "reason"
    assert refused.value.detail["reason"] in {"Use a reference name, not an ID or ARN.", "Value looks like a secret."}
    assert "999999999999" not in str(refused.value.detail)  # the refused value is never echoed
    assert "AKIA" not in str(refused.value.detail)


def test_b13_an_ordinary_revoke_reason_is_not_refused() -> None:
    _refuse_reference("rotated after a laptop change", "reason")  # returns None, raises nothing
    assert RevokeIn(reason="rotated after a laptop change").reason == "rotated after a laptop change"
