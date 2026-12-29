"""T-C9 (API part, BUG-3): the audit list filters on the stored values and on action, request code and date range.

Run with the e2e-admin identity (admins and auditors may read the audit log). The browser part is in
web/e2e/acceptance/t-c9-audit-auditor.spec.ts.
"""

from __future__ import annotations

import datetime as dt

import pytest

from tests.e2e.client import ApiClient, SimulatedAgent

pytestmark = pytest.mark.usefixtures("identity")


def _rows(api: ApiClient, **params: str) -> list[dict[str, object]]:
    response = api.audit(limit=200, **params)
    assert response.status_code == 200, response.text
    body = response.json()
    assert isinstance(body, list)
    return body


def test_T_C9_outcome_filter_uses_the_stored_values(api: ApiClient) -> None:
    allowed = _rows(api, outcome="allowed")
    denied = _rows(api, outcome="denied")
    assert allowed, "the e2e stack has allowed events (for example request creates)"
    assert all(row["outcome"] == "allowed" for row in allowed)
    assert all(row["outcome"] == "denied" for row in denied)


def test_T_C9_action_filter_returns_only_that_action(api: ApiClient) -> None:
    created = api.create_request(summary="E2E T-C9 audit action filter")
    assert created.status_code == 201, created.text
    action = str(_rows(api, outcome="allowed")[0]["action"])
    rows = _rows(api, action=action)
    assert rows, f"the action {action} must have events"
    assert all(row["action"] == action for row in rows)
    assert _rows(api, action="no.such.action") == []


@pytest.mark.simulated
def test_T_C9_request_code_filter_returns_the_events_of_one_request(api: ApiClient, agent: SimulatedAgent) -> None:
    created = api.create_request(summary="E2E T-C9 audit request filter")
    assert created.status_code == 201, created.text
    code = created.json()["code"]
    agent.claim(code)  # a claim is audited against the request

    rows = _rows(api, request_code=code)
    assert rows, "the request's own audit events must be listed"
    assert all(row["target_type"] == "request" and row["target_id"] == code for row in rows)


def test_T_C9_date_range_filter_bounds_the_events(api: ApiClient) -> None:
    future = dt.datetime.now(dt.UTC) + dt.timedelta(days=1)
    assert _rows(api, since=future.isoformat()) == []
    assert _rows(api, until="2000-01-01T00:00:00Z") == []
    everything = _rows(api, since="2000-01-01T00:00:00Z", until=future.isoformat())
    assert everything, "events exist between 2000 and tomorrow"
