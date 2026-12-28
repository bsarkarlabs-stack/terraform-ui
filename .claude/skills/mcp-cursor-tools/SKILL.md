---
name: mcp-cursor-tools
description: Define, implement, or review the private MCP tools that let the Cursor IDE agent claim and work on SBE Terraform requests. Use when adding an MCP tool, changing its input or output, or configuring Cursor mcp.json for the platform.
---

# MCP tools for Cursor

Allowed tools (from the architecture document, section 6.2). Add nothing without a review.

| Tool | Purpose | Access |
|---|---|---|
| `list_pending_requests` | Requests for this project the caller may work on | read |
| `claim_request` | Take a lease (request ID, lease token, expiry) | scoped write |
| `get_request_configuration` | Normalised form data and schema version | read |
| `get_project_context` | Repo mapping, conventions, stack metadata | read |
| `get_aws_inventory` | Sanitised inventory for account and region | read |
| `get_terraform_schema` | Provider schema for the pinned version | read |
| `submit_code_diff` | Patch reference, base commit, summary, touched files | scoped write |
| `update_request_status` | Allowed transitions only | scoped write |
| `get_deployment_result` | Sanitised run status | read |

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
      "url": "http://localhost:8000/mcp",
      "headers": { "Authorization": "Bearer ${env:SBE_MCP_TOKEN}" }
    }
  }
}
```

- The token is set in the operator's environment, never written to the file.
- Verify on the installed Cursor version that `headers` are sent (a 2025 forum report said they were ignored). A 401 means the token is wrong or expired.
- Restart Cursor after editing `mcp.json`.

Tests: lease expiry blocks `submit_code_diff`; a second agent cannot claim a leased request; a tool call for another project is refused.
