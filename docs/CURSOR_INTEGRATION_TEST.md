# Cursor integration and end-to-end test (localhost)

Status of this guide: the MCP path was run end to end on localhost on 2027-01-01 (local time 18:2x IST), through a Python MCP client that acts like Cursor. The real Cursor IDE has **not** been connected yet. Each step says what was run and what was not.

## 0. Summary of the run

| Step | Result | Evidence |
|---|---|---|
| MCP endpoint refuses calls without the token | PASS (401) | curl |
| Create a new project | PASS (201). Slug `cursor-e2e-182247` | API |
| Create an enrollment code for `proj-demo` | PASS (201, 24 hours, single use) | API |
| `register_agent` with the code | PASS on `proj-demo`. A second use is refused | MCP client |
| `register_agent` on the new project | **REFUSED.** The MCP server serves only `proj-demo` (`SBE_MCP_PROJECTS: proj-demo` in docker-compose.yml) | MCP client |
| `list_pending_requests` | PASS. Returns pending requests | MCP client |
| `claim_request` | PASS. Returns the workspace and base revision | MCP client |
| `get_request_configuration` and `heartbeat` | PASS | MCP client |
| Edit the workspace file, then `submit_code_diff` | PASS. Outcome `accepted`, state `CodeReady` | MCP client |
| Validation of the submitted change | **FAILED** with `provider_block` at main.tf line 15 (the fixture's own provider block, not the comment) | API validation endpoint |
| Correction feedback panel on the request page | PASS (server-rendered text). Browser visual check still open | curl on the page |
| Cursor context and Recovery timeline panels on the request page | PASS (server-rendered). Browser visual check still open | curl on the page |
| Real Cursor IDE connection | **NOT RUN** | — |

## 1. Prerequisites

1. Local stack up: `http://localhost:8000/health` returns `{"status":"ok"}`.
2. `SBE_MCP_TOKEN` in the local `.env`. Never paste it into chat, logs or docs.
3. The API container must read that token. **Known trap:** a stale `SBE_MCP_TOKEN` in the Windows shell environment overrides `.env`. Check the container's token length (`docker compose -p sbe-aarav-live exec -T api sh -c 'echo ${#SBE_MCP_TOKEN}'`). It must be 64. If it is not, recreate the API with `env -u SBE_MCP_TOKEN docker compose -p sbe-aarav-live up -d api`.

## 2. Create a project

1. Open `http://localhost:3000/projects/new`, or call `POST /api/v1/projects` with `{"slug","name","description"}`.
2. The project is created with you as admin.

**Limit:** the MCP server only serves the projects listed in `SBE_MCP_PROJECTS`. Today that is `proj-demo`. A new project gets its enrollment code but cannot register an agent. Adding it needs a config change (the owner decides), e.g. a comma list in `SBE_MCP_PROJECTS`.

## 3. Enrollment code

1. Create a code: `POST http://localhost:8000/api/v1/projects/<slug>/agent-enrollments`. The response has `code`, `session_credential` and `expires_at`. The code and the session credential are shown once. The code is single use. Only digests are stored (migration 0033).
2. The Connect Cursor panel on the project's Agents page has the same button, in three steps: create a code, set up Cursor, check the connection.
3. Registration must present the session credential that came with the code. A different credential is refused (`credential_mismatch`) and the code stays unused.
4. Reconnecting with a new code ends the agent's older enrollment session in the same transaction. If the agent still holds a lease, registration is refused (`agent_busy`).
5. Rotation (`POST /api/v1/projects/<slug>/agents/<name>/rotate`, or the Rotate button per agent) ends the agent's open sessions, releases their leases as revoke does, and returns a new code and credential once.
6. Status of this section: the API and database behaviour above is implemented. The database tests for it are in `api/tests/db/test_enrollment_credentials_rotation.py` and the existing enrollment tests. Those run in the PostgreSQL container, which is recorded separately. Nothing here has been run in real Cursor yet.

## 4. Connect an agent (what the MCP client did)

Cursor must send these headers on every call to `http://localhost:8000/mcp/`:

- `Authorization: Bearer <SBE_MCP_TOKEN>`
- `x-sbe-agent-session: sbe_agent_<32 hex>.<43+ url-safe chars>`, a credential the client makes for itself
- `Accept: application/json, text/event-stream`

The session starts with `initialize`, then `notifications/initialized`, then `tools/call`.

Tool order used in the run:

1. `register_agent` with `project_slug`, `agent_name`, `enrollment_code`
2. `list_pending_requests`
3. `claim_request` with `request_id` and `holder`
4. `get_request_configuration`
5. `heartbeat`
6. edit the workspace file (on the laptop, under `work/<request-id>/`)
7. `submit_code_diff` with `request_id`

Expected failures to test: a reused code is refused (confirmed), a code for another project is refused (confirmed by the scope rule), a session on another project is refused.

**Not verified:** the exact `mcp.json` format for Cursor. The steps above are the protocol, not a tested Cursor config.

## 5. What the portal shows

Open `http://localhost:3000/requests/<code>?project=<slug>`. For the test request `req-39e7e2a7`:

- **Correction feedback** shows: "Correct the code in Cursor and submit it again. The portal does not write Terraform." with the `provider_block` finding at `main.tf:15`.
- **Cursor context** and **Recovery timeline** panels are present.

Still to check in a browser: layout, wording, and that the panels update after a fix.

## 6. Open gaps (ordered by impact)

1. **Real Cursor not connected.** Needs the MCP settings format confirmed on a real Cursor, including whether it expands `${env:NAME}` references in headers (the settings snippet relies on it).
2. **Enrollment screen.** Built on the Agents page (three steps). Its first real use in Cursor is still open.
3. **MCP projects allowlist.** New projects cannot be used by an agent until `SBE_MCP_PROJECTS` includes them.
4. **Fixture fails validation.** The mock fixture `main.tf` has a `provider` block, which the validator rejects (`provider_block`). The fixture needs a fix, or the rule needs a decision, before a clean pass can be shown. This is a product decision, not a test bug.
5. **Correct-and-resubmit loop not run.** The next step is to remove the provider block in the workspace, resubmit, and confirm the request moves on.
