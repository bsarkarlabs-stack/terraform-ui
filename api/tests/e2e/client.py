"""Test clients for the acceptance stack (Stage C.10). TEST-ONLY.

- ApiClient: REST calls to the e2e API over HTTP (httpx). The identity is the one the running API was started with
  (SBE_DEV_USER set by stack.py); the client never sends an identity.
- SimulatedAgent: the simulated Cursor side. It speaks MCP through the `mcp` SDK (streamable HTTP, bearer token)
  and writes the changes into the workspace folder that the API created on claim. This stands in for Cursor until
  Stage E. It is labelled "simulated agent (test client)" everywhere it is shown.
  The session credential is made by this client and sent in the x-sbe-agent-session header (E23-1). It is never a
  tool argument. The lease token stays on the server.

Values come from the environment, with the local defaults of the acceptance stack:
  E2E_API_URL   default http://127.0.0.1:18000
  E2E_MCP_TOKEN default the fake token of stack.py (SBE_MCP_TOKEN in the e2e API)
  E2E_WORK_DIR  default <repo>/work-e2e (bind-mounted to /var/lib/sbe/work in the e2e API container)
"""

from __future__ import annotations

import asyncio
import json
import os
import uuid
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
from mcp.types import TextContent

from app.domain.agent_source import SIMULATED_SOURCE, SOURCE_HEADER
from app.services.agent_session_auth import SESSION_HEADER, new_credential
from tests.e2e.stack import LOCAL_DEFAULTS

PROJECT = "proj-demo"
REPO_ROOT = Path(__file__).resolve().parents[3]
HOLDER = "e2e-sim-agent"  # letters, digits, dots, dashes, underscores (HOLDER_PATTERN)


def api_url() -> str:
    return os.environ.get("E2E_API_URL", "http://127.0.0.1:18000").rstrip("/")


def mcp_token() -> str:
    return os.environ.get("E2E_MCP_TOKEN", LOCAL_DEFAULTS["SBE_MCP_TOKEN"])


def work_dir() -> Path:
    return Path(os.environ.get("E2E_WORK_DIR", str(REPO_ROOT / "work-e2e")))


def new_key(prefix: str) -> str:
    """An Idempotency-Key with 8 to 128 allowed characters, unique per call."""
    return f"{prefix}-{uuid.uuid4().hex}"


def subnet_configuration() -> dict[str, str]:
    """A valid aws_subnet configuration with a CIDR that is unlikely to repeat (no two open requests may match)."""
    n = uuid.uuid4().int
    return {
        "vpc_id": "vpc-mock-01",
        "subnet_name": f"e2e-{uuid.uuid4().hex[:12]}",
        # Inside the mock VPC (10.10.0.0/16) and clear of its two existing /24 subnets.
        "cidr_block": f"10.10.{n % 250 + 3}.{n // 250 % 16 * 16}/28",
        "availability_zone": "mock-az-a",
        "route_table_id": "rtb-mock-private",
    }


class ApiClient:
    """REST calls to the e2e API. Raises on a transport error; returns the response for status checks."""

    def __init__(self, base: str | None = None) -> None:
        self.base = (base or api_url()).rstrip("/")
        self.http = httpx.Client(base_url=self.base, timeout=30.0)

    def close(self) -> None:
        self.http.close()

    def _path(self, suffix: str) -> str:
        return f"/api/v1/projects/{PROJECT}{suffix}"

    def create_request(
        self,
        *,
        summary: str,
        target_key: str = "unified-uat",
        configuration: dict[str, Any] | None = None,
        key: str | None = None,
    ) -> httpx.Response:
        body = {
            "target_key": target_key,
            "operation": "create",
            "resource_type": "aws_subnet",
            "summary": summary,
            "configuration": configuration or subnet_configuration(),
        }
        return self.http.post(self._path("/requests"), json=body, headers={"Idempotency-Key": key or new_key("e2e")})

    def get_request(self, code: str) -> httpx.Response:
        return self.http.get(self._path(f"/requests/{code}"))

    def list_requests(self, *, state: str | None = None, limit: int = 100) -> httpx.Response:
        params: dict[str, Any] = {"limit": limit}
        if state is not None:
            params["state"] = state
        return self.http.get(self._path("/requests"), params=params)

    def diff(self, code: str) -> httpx.Response:
        return self.http.get(self._path(f"/requests/{code}/diff"))

    def audit(self, **params: Any) -> httpx.Response:
        return self.http.get(self._path("/audit"), params=params)

    def health(self) -> httpx.Response:
        return self.http.get("/health")

    def events_url(self) -> str:
        return f"{self.base}{self._path('/events/stream')}"

    def create_enrollment(self) -> httpx.Response:
        return self.http.post(self._path("/agent-enrollments"))


class McpToolError(RuntimeError):
    """A tool refused the call. The text is the refusal the agent would see."""


def _first_text(content: list[Any]) -> str:
    """The text of the first content block. Refusals and JSON replies are text blocks."""
    first = content[0] if content else None
    if isinstance(first, TextContent):
        return first.text
    return "tool error"


async def _call_tool(name: str, arguments: dict[str, Any], credential: str) -> Any:
    # The declared source (A9): this client is the simulated test client, so every session it opens is labelled so.
    # E23-1: the session credential is an HTTP header, never a tool argument.
    headers = {
        "Authorization": f"Bearer {mcp_token()}",
        SOURCE_HEADER: SIMULATED_SOURCE,
        SESSION_HEADER: credential,
    }
    async with streamablehttp_client(f"{api_url()}/mcp/", headers=headers) as (read, write, _session_id):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool(name, arguments)
    if result.isError:
        raise McpToolError(_first_text(result.content))
    structured = result.structuredContent
    if isinstance(structured, dict) and set(structured) == {"result"}:
        return structured["result"]
    if isinstance(structured, dict):
        return structured
    return json.loads(_first_text(result.content))


def _as_dict(value: object) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise TypeError(f"expected a JSON object from the tool, got {type(value).__name__}")
    return value


def _as_list(value: object) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        raise TypeError(f"expected a JSON list from the tool, got {type(value).__name__}")
    return [_as_dict(item) for item in value]


class SimulatedAgent:
    """The simulated Cursor side: MCP calls plus the workspace edits a Cursor IDE would make."""

    def __init__(self, holder: str = HOLDER) -> None:
        self.holder = holder
        self.credential = new_credential()
        self.registered = False
        self.workspaces: dict[str, str] = {}

    def _ensure_registered(self) -> None:
        if self.registered:
            return
        api = ApiClient()
        try:
            enrollment = api.create_enrollment()
            if enrollment.status_code != 201:
                raise McpToolError(f"enrollment refused: HTTP {enrollment.status_code}")
            body = enrollment.json()
            code = str(body["code"])
            # The server generates the session credential at enrollment and shows it once. Registration must present
            # that value, not a credential this client made, or the audit refuses it with credential_mismatch (409).
            self.credential = str(body["session_credential"])
        finally:
            api.close()
        self.call(
            "register_agent",
            project_slug=PROJECT,
            agent_name=self.holder,
            enrollment_code=code,
        )
        self.registered = True

    def call(self, name: str, **arguments: Any) -> Any:
        if name != "register_agent":
            self._ensure_registered()
        return asyncio.run(_call_tool(name, arguments, self.credential))

    def claim(self, code: str) -> dict[str, Any]:
        claimed = _as_dict(self.call("claim_request", request_id=code, holder=self.holder))
        self.workspaces[code] = str(claimed["workspace"])
        return claimed

    def progress(self, code: str, message: str, percent: int | None = None) -> dict[str, Any]:
        return _as_dict(self.call("report_progress", request_id=code, message=message, percent=percent))

    def edit_workspace(self, code: str, files: Mapping[str, str | None]) -> None:
        """Write (str) or delete (None) files in the claimed workspace, as the Cursor IDE would. Paths are relative."""
        root = work_dir() / self.workspaces[code]
        if not root.is_dir():
            raise FileNotFoundError(f"workspace folder is not visible on the host: {root}")
        for relative, content in files.items():
            target = (root / relative).resolve()
            if root.resolve() not in target.parents:
                raise ValueError("edit path escapes the workspace")
            if content is None:
                target.unlink(missing_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8", newline="\n")

    def submit_diff(self, code: str) -> dict[str, Any]:
        return _as_dict(self.call("submit_code_diff", request_id=code))

    def fail(self, code: str) -> dict[str, Any]:
        return _as_dict(self.call("update_request_status", request_id=code, target_state="Failed"))

    def create_from_cursor(
        self,
        *,
        summary: str,
        idempotency_key: str,
        configuration: dict[str, Any] | None = None,
        target_key: str = "unified-uat",
    ) -> dict[str, Any]:
        return _as_dict(
            self.call(
                "create_request_from_cursor",
                project_slug=PROJECT,
                holder=self.holder,
                target_key=target_key,
                operation="create",
                resource_type="aws_subnet",
                summary=summary,
                configuration=configuration or subnet_configuration(),
                idempotency_key=idempotency_key,
            )
        )

    def list_pending(self) -> list[dict[str, Any]]:
        return _as_list(self.call("list_pending_requests"))

    def stack_directory(self, code: str) -> str:
        """The folder submit is held to. '.' means the repository root."""
        found = _as_dict(self.call("get_request_stack_directory", request_id=code))
        stack = found.get("stack_directory")
        if stack is None or str(stack).strip() in ("", ".", "./"):
            return "."
        return str(stack).strip().replace("\\", "/")

    def edit_marker(self, code: str) -> None:
        """Write the simulated change as top-level files of the request stack."""
        self.edit_workspace(code, marker_files(code, self.stack_directory(code)))


def stack_top_level(stack: str | None, name: str) -> str:
    """A file at the top of the request stack. '.' (or empty) means the repository root."""
    folder = "." if stack is None else str(stack).strip().replace("\\", "/")
    if folder in ("", ".", "./"):
        return name
    return f"{folder.strip('/')}/{name}"


def marker_paths(stack: str | None = ".") -> tuple[str, str]:
    """(main.tf, marker.tf) paths for the request stack."""
    return stack_top_level(stack, "main.tf"), stack_top_level(stack, "marker.tf")


def marker_files(code: str, stack: str | None = ".") -> dict[str, str]:
    """The change the simulated agent makes: one new top-level stack file and one main.tf edit in that stack.

    Validation allows only top-level files of the stack (`dirname(path) == stack`). A nested path such as
    `e2e/marker.tf` is refused as path-outside-stack when the stack is `.`.
    """
    main_name, marker_name = marker_paths(stack)
    return {
        marker_name: f'# e2e marker {code}\nlocals {{\n  e2e_marker = "{code}"\n}}\n',
        main_name: (Path(REPO_ROOT / "tests/fixtures/hcl/valid-subnet/main.tf").read_text(encoding="utf-8"))
        + f"\n# e2e marker {code}\n",
    }
