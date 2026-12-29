"""Stage J.2 (offboarding rule and per-person identity mapping): T-J2-01.

Source: docs/design/stage-j-plan.md (section 3, row T-J2-01; J.2 in section 2) and .claude/tasks/leads/lead-stage-j.md.
The row says the check runs against PostgreSQL. It is kept here in the unit tree as the owner asked; when J.2 exists it
should move to api/tests/db/test_stage_j_offboarding.py. Strict xfail: no offboarding service exists yet.
"""

from __future__ import annotations

import pytest

XFAIL_REASON = "J.2 not implemented; no phase file"


@pytest.mark.xfail(strict=True, reason=XFAIL_REASON)
def test_t_j2_01_removed_member_loses_access_on_the_next_request() -> None:
    # T-J2-01: a removed member loses access on the next request (offboarding rule).
    from app.services.offboarding import offboard_member  # not built yet

    # Alice is a member of project-a before removal. The removal is recorded, then her very next request must be
    # refused, with no cached grant or lease keeping access alive.
    result = offboard_member(project="project-a", login="alice")
    next_request_status = result.check_access(project="project-a", login="alice")
    assert next_request_status == 404
