---
name: mcp-cursor-tools
description: Define, implement, or review the private MCP tools that let the Cursor IDE agent claim and work on SBE Terraform requests. Use when adding an MCP tool, changing its input or output, or configuring Cursor mcp.json for the platform.
---

# MCP tools for Cursor

Allowed tools (from the architecture document, section 6.2). Add nothing without a review.

| Tool | Purpose | Access |
|---|---|---|
| `server_status` | Reachability check. No project or AWS data | read |
| `register_agent` | Register an agent session in one project with a single-use enrollment code | scoped write |
| `list_pending_requests` | Requests for this project the caller may work on | read |
| `claim_request` | Take a lease (request ID, lease token, expiry) | scoped write |
| `get_request_configuration` | Normalised form data and schema version | read |
| `heartbeat` | Tell the platform the agent is still working. Does not extend the lease | scoped write |
| `report_progress` | Short progress line (1 to 200 characters) for the dashboard | scoped write |
| `get_project_context` | Active targets (restricted ones marked) and enabled resource types | read |
| `get_project_stack_context` | Targets with their stacks and the verified repository reference | read |
| `create_request_from_cursor` | Create a request from Cursor, same rules as the dashboard | scoped write |
| `get_aws_inventory` | Sanitised inventory for account and region | read |
| `get_terraform_schema` | Provider schema for the pinned version | read |
| `get_request_stack_directory` | Stack directory of a request the agent has claimed | read |
| `submit_code_diff` | Patch reference, base commit, summary, touched files | scoped write |
| `update_request_status` | Allowed transitions only | scoped write |
| `get_deployment_result` | Sanitised run status | read |

Status of the tools in code (29 Dec 2026, `api/app/mcp_server.py` on `int/project-2`; 16 tools):
- Built: `server_status`, `register_agent`, `list_pending_requests`, `claim_request`, `get_request_configuration`, `heartbeat`, `report_progress`, `get_project_context`, `get_project_stack_context`, `create_request_from_cursor`, `get_aws_inventory`, `get_terraform_schema` (from the pinned provider snapshot; enabled types only), `get_request_stack_directory`, `submit_code_diff`, `update_request_status` (only Pending or Failed by the agent).
- Stub: `get_deployment_result` (raises a not-configured error until Stage G).
- Not built: none.
- Rules live in `api/app/services/request_queue.py` (scope, lease, expiry, transitions), `api/app/services/workspace.py` (clone, diff, paths), `api/app/services/agent_enrollment.py` (registration) and `api/app/services/cursor_context.py` (stack reads). Tool functions only call them.
- `submit_code_diff` takes no diff or file list from the agent. The backend stages the clone and reads both.

Never expose: shell execution, arbitrary file paths, raw secrets, AWS mutation, `terraform apply`, or workflow file edits.

Implementation rules:
- Every tool checks project membership and lease ownership on the server. Do not trust IDs from the model.
- The clone path comes from the server-side lease, never from tool input.
- Input and output are JSON with a schema. Reject unknown fields.
- Log every call with request ID, tool name, and outcome. Do not log payloads that could contain secrets.

Cursor configuration (project file `.cursor/mcp.json`, committed without secrets):

```json
{
  "mcpServers": {
    "sbe-infrastructure": {
      "url": "http://127.0.0.1:8000/mcp/",
      "headers": { "Authorization": "Bearer ${env:SBE_MCP_TOKEN}" }
    }
  }
}
```

- The token is set in the operator's environment, never written to the file.
- Verify on the installed Cursor version that `headers` are sent (a 2025 forum report said they were ignored). A 401 means the token is wrong or expired.
- Restart Cursor after editing `mcp.json`.

Tests: lease expiry blocks `submit_code_diff`; a second agent cannot claim a leased request; a tool call for another project is refused.
