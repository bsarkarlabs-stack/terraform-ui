"""C0-2: every API call the web makes must exist in the API's own OpenAPI schema, with the same field names.

The web reads the platform API from lib/api/*.ts (apiGet, apiGetWithTotal, apiPost, apiPatch, apiCall) and from the SSE
proxy in app/api/events/route.ts. For each call this test:

- checks that the route exists with that method (a renamed or removed route fails here, not in the browser);
- checks that every field the web sends in the request body exists in the route's request schema;
- checks that every field the web reads from the response type exists in the route's response schema, including
  nested objects, and that a list in the web matches a list in the schema.

The schema is the one the app generates (create_app(...).openapi()), not a hand-written list. The web's types are
read from the TypeScript declarations in lib/api/*.ts. A field the web uses that the schema does not have fails the
test, with the route, the field and the path to it.

The web folder is outside the test container's mount (only ./api is mounted), so the test skips inside that
container with a reason. Run it on the host, where the whole repository is present:
    api\\.venv\\Scripts\\pytest.exe tests\\contract\\test_web_api_contract.py
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from app.main import create_app
from app.store.requests import InMemoryRequestStore

REPO = Path(__file__).resolve().parents[3]
WEB = REPO / "web"
API_CLIENT = WEB / "lib" / "api"

CALL = re.compile(
    r"api(?P<fn>GetWithTotal|Get|Post|Patch|Call)\s*(?:<(?P<generic>[^()]*?)>)?\(\s*"
    r'(?:"(?P<verb>[A-Z]+)"\s*,\s*)?'
    r'(?:"(?P<quoted>[^"]+)"|`(?P<template>[^`]+)`)'
    r"(?:\s*,\s*(?P<body>\{[^{}]*\}|[A-Za-z_]\w*))?"
)
SSE = re.compile(r"\$\{API_BASE\}(/api/v1/[^`\"]+)`")
VERBS = {"Get": "GET", "GetWithTotal": "GET", "Post": "POST", "Patch": "PATCH"}
TYPE_DECL = re.compile(r"export\s+type\s+(\w+)\s*=\s*")
FIELD = re.compile(r"^(\w+)\??\s*:\s*(.+)$")
MIN_CALLS = 20
MIN_FIELDS = 60


@dataclass(frozen=True)
class WebCall:
    verb: str
    path: str
    source: str
    fn: str
    response: str | None  # the generic type text, e.g. "ProjectOut[]"; None when the call has no type argument
    body: dict[str, str] | None  # field name -> field type text ("" for a field with no type in an object literal)


def _normalize(path: str) -> str:
    # Drop the query: the query is added in template literals after the path, e.g. ${query ? `?${query}` : ""} in
    # requests.ts, ${pagingQuery(paging)} in audit-and-connections.ts and ${toQueryString(query)} in inventory.ts.
    # Path parameters use segment(...) or a name.
    path = re.split(r"\?|\$\{query|\$\{pagingQuery|\$\{toQueryString", path)[0]
    return re.sub(r"\$\{[^}]*\}|\{[^}]*\}", "{}", path)


def _client_sources() -> list[Path]:
    return sorted(p for p in API_CLIENT.glob("*.ts") if not p.name.endswith(".test.ts"))


def _type_text(text: str, start: int) -> str:
    # The text of one type declaration: from its start up to the ';' that ends it, outside any brackets.
    depth = 0
    for index in range(start, len(text)):
        char = text[index]
        if char in "{[(<":
            depth += 1
        elif char in "}])>":
            depth -= 1
        elif char == ";" and depth == 0:
            return text[start:index]
    raise ValueError("type declaration without ';'")


def _declared_types() -> dict[str, str]:
    types: dict[str, str] = {}
    for source in _client_sources():
        text = source.read_text(encoding="utf-8")
        for match in TYPE_DECL.finditer(text):
            types[match.group(1)] = _type_text(text, match.end())
    return types


def _split_top(text: str, separators: str) -> list[str]:
    # Split at the separators that are outside every bracket.
    parts: list[str] = []
    depth = 0
    current: list[str] = []
    for char in text:
        if char in "{[(<":
            depth += 1
        elif char in "}])>":
            depth -= 1
        if depth == 0 and char in separators:
            parts.append("".join(current))
            current = []
        else:
            current.append(char)
    parts.append("".join(current))
    return parts


def _strip_comments(text: str) -> str:
    return re.sub(r"//[^\n]*", "", text)


def _fields(type_text: str, types: dict[str, str], depth: int = 0) -> dict[str, str]:
    """The fields of a TypeScript object type, following named types and intersections (A & B)."""
    fields: dict[str, str] = {}
    if depth > 5:
        return fields
    for part in _split_top(type_text, "&|"):
        part = part.strip()
        while part.startswith("(") and part.endswith(")"):
            part = part[1:-1].strip()
        if part.endswith("[]"):
            part = part[:-2].strip()
        if part.startswith("{"):
            inner = _strip_comments(part[1 : part.rindex("}")])
            for entry in _split_top(inner, ";,\n"):
                match = FIELD.match(entry.strip())
                if match:
                    fields[match.group(1)] = match.group(2).strip()
        elif re.fullmatch(r"\w+", part) and part in types:
            fields.update(_fields(types[part], types, depth + 1))
    return fields


def _literal_keys(literal: str) -> list[str]:
    inner = literal.strip()[1:-1]
    return [part.split(":")[0].strip() for part in inner.split(",") if part.strip()]


def _identifier_type(text: str, position: int, name: str) -> str:
    # The declared type of a parameter, read from the signature of the function that contains the call.
    start = text.rfind("function ", 0, position)
    signature = text[start:position]
    match = re.search(rf"\b{name}\s*:\s*(\{{[^{{}}]*\}}|[A-Za-z_]\w*)", signature)
    if match is None:
        raise ValueError(f"no declared type for the parameter {name} before offset {position}")
    return match.group(1)


def _web_operations() -> list[WebCall]:
    types = _declared_types()
    calls: list[WebCall] = []
    for source in _client_sources():
        text = source.read_text(encoding="utf-8")
        for match in CALL.finditer(text):
            # client.ts passes its verb as a variable; that generic wrapper has no literal path, so CALL skips it.
            verb = match.group("verb") or VERBS.get(match.group("fn"))
            if verb is None:
                continue
            path = _normalize(match.group("quoted") or match.group("template"))
            body: dict[str, str] | None = None
            body_arg = match.group("body")
            if body_arg is not None:
                if body_arg.startswith("{"):
                    body = {key: "" for key in _literal_keys(body_arg)}
                else:
                    body = _fields(_identifier_type(text, match.start(), body_arg), types)
            calls.append(
                WebCall(
                    verb=verb,
                    path=path,
                    source=source.name,
                    fn=match.group("fn"),
                    response=match.group("generic"),
                    body=body,
                )
            )
    return calls


def _web_calls() -> set[tuple[str, str]]:
    calls = {(call.verb, call.path) for call in _web_operations()}
    sse_source = (WEB / "app" / "api" / "events" / "route.ts").read_text(encoding="utf-8")
    for path in SSE.findall(sse_source):
        calls.add(("GET", _normalize(path)))
    return calls


def _schema() -> dict[str, Any]:
    result: dict[str, Any] = create_app(store=InMemoryRequestStore()).openapi()
    return result


def _api_routes() -> set[tuple[str, str]]:
    routes: set[tuple[str, str]] = set()
    for path, operations in _schema()["paths"].items():
        for method in operations:
            routes.add((method.upper(), _normalize(path)))
    return routes


def _resolve(node: dict[str, Any] | None, components: dict[str, Any]) -> dict[str, Any] | None:
    # Follow $ref and the non-null branch of anyOf/oneOf (FastAPI writes Optional fields that way).
    for _ in range(10):
        if node is None:
            return None
        if "$ref" in node:
            node = components[node["$ref"].rsplit("/", 1)[-1]]
            continue
        alternatives = node.get("anyOf") or node.get("oneOf")
        if alternatives:
            node = next((alt for alt in alternatives if alt.get("type") != "null"), None)
            continue
        return node
    raise ValueError("schema reference loop")


def _operations(schema: dict[str, Any]) -> dict[tuple[str, str], dict[str, Any]]:
    operations: dict[tuple[str, str], dict[str, Any]] = {}
    for path, methods in schema["paths"].items():
        for method, operation in methods.items():
            operations[(method.upper(), _normalize(path))] = operation
    return operations


def _json_schema(content_owner: dict[str, Any]) -> dict[str, Any] | None:
    content = content_owner.get("content", {}).get("application/json", {})
    result: dict[str, Any] | None = content.get("schema")
    return result


def _compare(
    fields: dict[str, str],
    node: dict[str, Any] | None,
    components: dict[str, Any],
    types: dict[str, str],
    where: str,
    problems: list[str],
    depth: int = 0,
) -> int:
    """Check each web field against the schema object; return how many fields were checked."""
    checked = 0
    properties: dict[str, Any] = (node or {}).get("properties", {})
    for name, type_text in sorted(fields.items()):
        here = f"{where}.{name}"
        checked += 1
        if name not in properties:
            problems.append(f"{here}: not in the OpenAPI schema")
            continue
        raw = _resolve(properties[name], components)
        web_is_list = type_text.strip().endswith("[]")
        schema_is_list = raw is not None and raw.get("type") == "array"
        child = _resolve(raw.get("items"), components) if schema_is_list and raw is not None else raw
        if web_is_list != schema_is_list:
            problems.append(f"{here}: list shape differs (web list={web_is_list}, schema list={schema_is_list})")
            continue
        nested = _fields(type_text, types)
        if not nested or depth >= 5:
            continue
        if child is None:
            problems.append(f"{here}: the web reads fields {sorted(nested)} but the schema has no object here")
            continue
        checked += _compare(nested, child, components, types, here, problems, depth + 1)
    return checked


@pytest.mark.skipif(not WEB.is_dir(), reason="web/ is not mounted here; run this test on the host (see module doc)")
def test_c0_02_every_web_call_exists_in_the_api() -> None:
    calls = _web_calls()
    routes = _api_routes()
    # Guard against the extraction silently matching nothing.
    assert len(calls) >= MIN_CALLS, f"only {len(calls)} web calls were found"
    missing = sorted(call for call in calls if call not in routes)
    assert missing == [], f"web calls with no matching API route: {missing}"


@pytest.mark.skipif(not WEB.is_dir(), reason="web/ is not mounted here; run this test on the host (see module doc)")
def test_c0_02_every_web_field_is_in_the_openapi_schema() -> None:
    schema = _schema()
    components: dict[str, Any] = schema.get("components", {}).get("schemas", {})
    operations = _operations(schema)
    types = _declared_types()
    calls = _web_operations()
    assert len(calls) >= MIN_CALLS, f"only {len(calls)} web calls were found"

    problems: list[str] = []
    fields_checked = 0
    for call in calls:
        where = f"{call.verb} {call.path} ({call.source}, {call.fn})"
        operation = operations.get((call.verb, call.path))
        if operation is None:
            problems.append(f"{where}: no such route in the OpenAPI schema")
            continue
        if call.body is not None:
            request = _resolve(_json_schema(operation.get("requestBody", {})), components)
            if request is None:
                problems.append(f"{where}: the web sends a body but the route has no request schema")
            else:
                fields_checked += _compare(call.body, request, components, types, f"{where} request", problems)
        if call.response is not None:
            web_type = call.response.strip()
            web_is_list = web_type.endswith("[]") or call.fn == "GetWithTotal"
            response_schema = next(
                (
                    _json_schema(operation["responses"][code])
                    for code in ("200", "201", "202")
                    if code in operation.get("responses", {})
                ),
                None,
            )
            resolved = _resolve(response_schema, components)
            schema_is_list = resolved is not None and resolved.get("type") == "array"
            element = _resolve(resolved.get("items"), components) if schema_is_list and resolved else resolved
            if web_is_list != schema_is_list:
                problems.append(
                    f"{where} response: list shape differs (web list={web_is_list}, schema list={schema_is_list})"
                )
                continue
            fields = _fields(web_type, types)
            if fields and element is None:
                problems.append(
                    f"{where} response: the web reads {sorted(fields)} but the route has no response schema"
                )
                continue
            fields_checked += _compare(fields, element, components, types, f"{where} response", problems)

    assert fields_checked >= MIN_FIELDS, f"only {fields_checked} web fields were checked"
    assert problems == [], "web fields the OpenAPI schema does not have:\n" + "\n".join(problems)


@pytest.mark.skipif(not WEB.is_dir(), reason="web/ is not mounted here; run this test on the host (see module doc)")
def test_c0_02_sse_stream_is_in_the_api() -> None:
    assert ("GET", "/api/v1/projects/{}/events/stream") in _api_routes()
    assert ("GET", "/api/v1/projects/{}/events/stream") in _web_calls()
