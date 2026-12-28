"""Acceptance-stack tests (Stage C.10, TEST-ONLY). They need the sbe-e2e stack, started with stack.py.

They are opt-in: without SBE_E2E=1 every test in this folder is skipped with the reason below, so the normal API
suite (pytest api/tests) never starts a stack by accident. Start the stack first:

    cd api && .venv/Scripts/python -m tests.e2e.stack up --identity admin
    cd api && SBE_E2E=1 .venv/Scripts/python -m pytest tests/e2e -ra
"""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest

from tests.e2e.client import ApiClient, SimulatedAgent

STACK_REASON = "acceptance stack not running: set SBE_E2E=1 after `python -m tests.e2e.stack up`"


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if os.environ.get("SBE_E2E") == "1":
        return
    marker = pytest.mark.skip(reason=STACK_REASON)
    for item in items:
        if "tests/e2e/" in str(item.fspath).replace("\\", "/"):
            item.add_marker(marker)


@pytest.fixture(scope="session")
def api() -> Iterator[ApiClient]:
    client = ApiClient()
    try:
        yield client
    finally:
        client.close()


@pytest.fixture(scope="session")
def identity(api: ApiClient) -> str:
    """The login the running API resolves (SBE_DEV_USER). Tests that need admin rights check it first."""
    response = api.http.get("/api/v1/me")
    assert response.status_code == 200, response.text
    login = str(response.json()["login"])
    assert login == "e2e-admin", f"these tests need the e2e-admin identity, the API runs as {login}"
    return login


@pytest.fixture()
def agent() -> SimulatedAgent:
    return SimulatedAgent()
