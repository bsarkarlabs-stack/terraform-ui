"""C0-2: every API call the web makes must exist in the API's own OpenAPI schema.

The web reads the platform API from lib/api/*.ts (apiGet, apiPost, apiPatch, apiCall) and from the SSE proxy in
app/api/events/route.ts. This test extracts each method and path, normalizes path parameters, and checks that the
route exists with that method. A renamed or removed route fails here instead of in the browser.

The web folder is outside the test container's mount (only ./api is mounted), so the test skips inside that
container with a reason. Run it on the host, where the whole repository is present:
    api\\.venv\\Scripts\\pytest.exe tests\\contract\\test_web_api_contract.py
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from app.main import create_app
from app.store.requests import InMemoryRequestStore

REPO = Path(__file__).resolve().parents[3]
WEB = REPO / "web"

CALL = re.compile(
    r'api(?P<fn>Get|Post|Patch|Call)\s*(?:<[^()]*?>)?\(\s*(?:"(?P<verb>[A-Z]+)"\s*,\s*)?'
    r'(?:"(?P<quoted>[^"]+)"|`(?P<template>[^`]+)`)'
)
SSE = re.compile(r"\$\{API_BASE\}(/api/v1/[^`\"]+)`")
VERBS = {"Get": "GET", "Post": "POST", "Patch": "PATCH"}


def _normalize(path: str) -> str:
    # Drop the query: the query is added in template literals after the path, e.g. ${query ? `?${query}` : ""}.
    path = re.split(r"\?|\$\{query", path)[0]
    return re.sub(r"\$\{[^}]*\}|\{[^}]*\}", "{}", path)


def _web_calls() -> set[tuple[str, str]]:
    calls: set[tuple[str, str]] = set()
    for source in (WEB / "lib" / "api").glob("*.ts"):
        if source.name.endswith(".test.ts"):
            continue
        for match in CALL.finditer(source.read_text(encoding="utf-8")):
            # apiCall with a literal verb is the only Call form used; client.ts passes its verb as a variable,
            # and that generic wrapper is not a route, so it is skipped.
            verb = match.group("verb") or VERBS.get(match.group("fn"))
            if verb is None:
                continue
            path = match.group("quoted") or match.group("template")
            calls.add((verb, _normalize(path)))
    sse_source = (WEB / "app" / "api" / "events" / "route.ts").read_text(encoding="utf-8")
    for path in SSE.findall(sse_source):
        calls.add(("GET", _normalize(path)))
    return calls


def _api_routes() -> set[tuple[str, str]]:
    schema = create_app(store=InMemoryRequestStore()).openapi()
    routes: set[tuple[str, str]] = set()
    for path, operations in schema["paths"].items():
        for method in operations:
            routes.add((method.upper(), _normalize(path)))
    return routes


@pytest.mark.skipif(not WEB.is_dir(), reason="web/ is not mounted here; run this test on the host (see module doc)")
def test_c0_02_every_web_call_exists_in_the_api() -> None:
    calls = _web_calls()
    routes = _api_routes()
    # Guard against the extraction silently matching nothing.
    assert len(calls) >= 20, f"only {len(calls)} web calls were found"
    missing = sorted(call for call in calls if call not in routes)
    assert missing == [], f"web calls with no matching API route: {missing}"


@pytest.mark.skipif(not WEB.is_dir(), reason="web/ is not mounted here; run this test on the host (see module doc)")
def test_c0_02_sse_stream_is_in_the_api() -> None:
    assert ("GET", "/api/v1/projects/{}/events/stream") in _api_routes()
    assert ("GET", "/api/v1/projects/{}/events/stream") in _web_calls()
