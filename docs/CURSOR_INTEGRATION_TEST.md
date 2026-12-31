# Cursor IDE integration and end-to-end test (localhost)

Read this first. The Cursor connection is only partly built. Each step below says whether it works today, and what is missing.

## 0. What is ready and what is not

| Part | State | Evidence |
|---|---|---|
| MCP endpoint `http://localhost:8000/mcp/` | Up. Without the bearer token it returns 401 (fail closed) | Checked on localhost |
| MCP tools (14): register_agent, list_pending_requests, claim_request, get_request_configuration, heartbeat, report_progress, get_project_context, get_deployment_result, get_terraform_schema, submit_code_diff, get_project_stack_context, get_request_stack_directory, server_status, authenticate | Built and tested through the MCP tool interface on the host | api/app/mcp_server.py |
| Enrollment code creation | API only: `POST /api/v1/projects/{slug}/agent-enrollments`. **No dashboard screen exists** | api/app/routers/agent_enrollments_api.py; no enrollment UI in web/ |
| Cursor-side configuration (mcp.json) | Not documented in the repo. The code says "Actual Cursor connection and enrollment are configured in Stage E" and "not through a live Cursor" | api/app/mcp_server.py docstring |
| Live Cursor run | **Not run.** No one has connected a real Cursor to this platform yet | — |
| Request context panels (E02, E04) | Endpoints checked on localhost (200). UI not browser-checked | docs/LOCAL_TEST_GUIDE.md |

**Blocker for a personal Cursor run:** there is no dashboard screen to create an agent enrollment code. The enrollment has to be created through the API, and the exact auth for that call is not confirmed yet. Until this is built or confirmed, the steps in section 3 cannot be completed by you alone.

## 1. Prerequisites

1. The local stack is running. `http://localhost:8000/health` returns `{"status":"ok"}`.
2. `SBE_MCP_TOKEN` is set in the local `.env`. Keep its value private: do not paste it into chat, logs or docs.
3. Cursor is installed on the same machine.
4. The flags `agent_recovery`, `cursor_context_panel`, `validation_feedback` and `plan_and_approval` are on (they are on now).

## 2. Create a new project (works today, UI)

1. Open `http://localhost:3000/projects/new`.
2. Enter a project name and a slug. Note the slug.
3. Confirm the project appears in the project list.

Expected: the project opens, and its Environments and Inventory pages load (they will be empty).

Not verified: the project creation form itself has not been run end to end on localhost. Record what you see.

## 3. Create an enrollment code and connect Cursor (BLOCKED until confirmed)

Intended steps (from the code, not yet run):

1. Create an enrollment code for the project: `POST http://localhost:8000/api/v1/projects/<slug>/agent-enrollments`. The response holds a single-use code valid for 24 hours. **Auth for this call is not confirmed.** The easiest reliable way is to ask the PM for the enrollment step to be built as a dashboard button.
2. Configure Cursor's MCP server (intended, not verified):
   - Server URL: `http://localhost:8000/mcp/`
   - Header `Authorization: Bearer <SBE_MCP_TOKEN>`
   - Header `x-sbe-agent-session: <a random credential you create on the client>`
3. In Cursor, call `register_agent` with the project slug, an agent name, the enrollment code. Expected: a session is created and the code can no longer be used.

Expected failures to test: a wrong or reused code is refused; a session for another project is refused.

## 4. Run one end-to-end request (after section 3 works)

1. In the portal, open `http://localhost:3000/requests/new?project=<slug>` and create a change request.
2. In Cursor, call `list_pending_requests`, then `claim_request` with that request id and a holder name.
3. Call `get_request_configuration` to read the request.
4. Edit the code in Cursor. Then call `submit_code_diff`. The platform runs validation.
5. Open the request page: `http://localhost:3000/requests/<code>?project=<slug>`.

Expected:
- The request shows the validation result.
- If validation fails, the **Correction feedback** panel shows "Correct the code in Cursor and submit it again. The portal does not write Terraform." (F06, not yet checked: needs a failed validation.)
- The **Cursor context** panel (E02) shows read-only context of the request.
- The **Recovery timeline** panel (E04) shows the recovery state.
- Plan review: `http://localhost:3000/requests/<code>/plan?project=<slug>`. Approval is available only after a plan exists.

## 5. What to record

For each step, write: pass, fail or not run; the exact screen or error text; the time. Send the list to the PM. Do not paste tokens, session credentials or `.env` values.

## 6. Open gaps (ordered by impact on this test)

1. No dashboard enrollment screen. The API route exists, but its auth for a browser or local owner is not confirmed.
2. The Cursor mcp.json format is not written down in the repo. Section 3 is an expectation until it is confirmed on a real Cursor.
3. No failed-validation request exists on localhost yet, so F06 cannot be checked.
4. The request-page panels are API-checked only.
