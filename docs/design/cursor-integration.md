# Design: Stage E Cursor integration (E.0 design, draft)

Status: **E.0 design drafted, awaiting Tech Lead and owner review; no code started.** This document is planning only. It adds no migration file, no code and no MCP tool. Code waits for owner review (CLAUDE.md working order).

Related: [phase 02e](../../.claude/tasks/02e-stage-e-cursor-integration.md) (items E.0 to E.21), [docs/decisions.md](../decisions.md), [cursor-data-sharing.md](cursor-data-sharing.md), [database.md](database.md), skill `mcp-cursor-tools`.

Sources checked for this draft: `api/app/mcp_server.py`, `api/app/services/request_queue.py`, `api/app/settings.py`, `api/app/config.py`, `api/app/routers/requests_api.py`, `api/app/services/workspace.py`, migrations `0001` to `0004b` (head is `0004b`, down_revision `0004a`).

## 0. Rules this design follows

1. **The Cursor Agent is the only thing that edits Terraform.** The platform never writes HCL. It stores the diff the agent submits, checks paths and size, and passes the request on. No deterministic Terraform writer, no separate AI API integration, no code generator.
2. **One platform MCP server, `sbe-infrastructure`, extended and not replaced.** A second server, the official HashiCorp Terraform MCP, is pending owner approval (section 9, item O-1). No AWS MCP server. The AI never holds AWS credentials.
3. **Manual IDE execution now.** The owner starts the Cursor agent by hand. MCP never starts Cursor. The mode is recorded on each job.
4. **Simulated tests first.** Tests use the simulated MCP client from Stage C. Real Cursor tests are marked `cursor_real` and run only when the owner confirms the setup.
5. **The source repository is read, not written.** The agent works in a disposable, sanitized workspace. Nothing is committed or pushed in Stage E.
6. **Production deployment approval stays in Stage G.** Nothing in Stage E approves a deployment (see open item O-3).

## 1. Enrollment, agent sessions and revocation (E.1, E.12)

Pilot access model (owner decision, 28 Dec 2026, [decisions.md](../decisions.md)): one shared bearer token (`SBE_MCP_TOKEN`) reaches the MCP endpoint. Each agent then registers with a project-bound enrollment code and receives its own session credential. Per-agent bearer tokens are deferred.

### 1.1 Enrollment code

- A project admin creates an enrollment code on the dashboard. The code is single use, bound to one project, and expires 24 hours after creation.
- The code is shown once. Only its SHA-256 digest is stored.
- `register_agent` needs the shared bearer token and a valid, unused, unexpired enrollment code for the project. Without a valid code, no session is created, so an agent cannot register itself into another project.
- Redemption is atomic: one `UPDATE agent_enrollments ... WHERE used_at IS NULL AND expires_at > now() RETURNING id`. A second use fails.

### 1.2 Session credential

- `register_agent` creates or reuses an `agents` row for the project (name from `holder`) and creates an `agent_sessions` row with `execution_mode = manual_ide`, `status = active`, `expires_at = now + SBE_AGENT_SESSION_HOURS` (default 12).
- The session credential is random, returned once, and stored only as a SHA-256 digest (`agent_sessions.credential_digest`, added in migration 0005, section 7).
- No credential or token value is written to the audit row, to `platform_events` or to `work/_activity.log`. Audit rows record the outcome and the tool name only.

### 1.3 Every call is checked

Each tool, except `server_status` and `register_agent`, checks in this order:
1. The bearer token (`SBE_MCP_TOKEN`). Missing or wrong: HTTP 401.
2. The session credential. Unknown digest, `status` not `active`, `expires_at` in the past, or `revoked_at` set: refused.
3. Project scope. The project comes from the session, not from the tool input. A `project_slug` argument must match the session's project. A request id that belongs to another project gives the same message as an unknown id.
4. Lease proof, where the tool needs one (`lease_token` and, for renewal, `fencing_epoch`).

A denied call is refused and audited with outcome `denied`.

### 1.4 Expiry and revocation

- **Expiry.** When `expires_at` passes, the session is refused at once by the time check. The background sweep then sets `status = closed`, `ended_at`, `revoked_reason = 'expired'` and releases any lease with reason `session_expired`. Event: `agent.closed`.
- **Revocation.** A project admin revokes a session on the dashboard. The platform sets `status = closed`, `ended_at`, `revoked_at`, `revoked_reason = 'admin_revoked'`, and releases the lease with reason `session_revoked`. Event: `agent.revoked`. Revoked sessions are refused on every tool.
- **Lost.** No heartbeat within `SBE_HEARTBEAT_TIMEOUT_SECONDS` (default 120) sets `status = lost`. The lease rule for a lost session is open item O-5.
- The check constraint `ck_agent_sessions_ended_matches_status` (`status = 'closed'` exactly when `ended_at` is set) applies to every closing path above.

### 1.5 Project scope per tool (summary)

| Tool group | Scope rule |
|---|---|
| `server_status` | Bearer token only. No project data. |
| `register_agent` | Bearer token and a valid enrollment code for one project. Creates a session for that project only. |
| Pending and claim (`list_pending_requests`, `claim_request`) | Session project. Only requests in that project. |
| Lease tools (`get_request_configuration`, `heartbeat`, `report_progress`, `renew_lease`, `submit_code_diff`, `update_request_status`) | Session project, and the lease token must belong to this session. |
| Project reads (`get_project_context`, `get_aws_inventory`, `get_terraform_schema`) | Session project for project data. The schema is global but enabled types only. |
| Request creation (`create_request_from_cursor`) | Session project. Restricted targets refused (existing rule). |

The environment variable `SBE_MCP_PROJECTS` (Stage B) is the current scope. Under this design the session's project replaces it. Whether to keep it as an extra cap is open item O-7.

## 2. Session credential transport (open, O-4)

The session credential has to reach each tool call. Two options:

- **(a) Tool argument.** The agent passes `session_credential` on each call, the same way it already passes `lease_token`. Works with Cursor without setup. The credential then appears in the agent's chat context, so the owner must accept that. Recommended for the pilot, with the logging rules above.
- **(b) HTTP header.** The owner copies the credential into a Windows user variable and `.cursor/mcp.json` sends it as a header (`${env:...}` reference only). Keeps it out of the chat, but needs a manual step per session, and the Cursor header support is not yet verified on the installed version (see `mcp-cursor-tools`).

This design assumes (a) until the owner decides.

## 3. Claim, lease and workspace flow (E.2, E.5, E.7, E.13, E.16)

```
Dashboard or Cursor request -> requests row (Pending), jobs row (queued, manual_ide)
Agent: list_pending_requests            (session scope)
Agent: claim_request(request_id)        atomic claim (B.4); returns lease_token once,
                                        fencing_epoch, lease_expires_at (15 min),
                                        workspace name and host path work/<name>;
                                        records base_ref and base_commit_sha on the attempt
Platform: creates a sanitized workspace (section 5)
Agent: get_request_configuration(request_id, lease_token)
Agent: edits files under the stack source_dir only
Agent: report_progress / heartbeat      (no lease change)
Agent: renew_lease(request_id, lease_token, fencing_epoch)   while working; cap 2 h total
Agent: submit_code_diff(request_id, lease_token)
        -> CodeReady (accepted) or validation_failed (structured errors, stub until Stage F)
Agent: update_request_status(request_id, lease_token, "Pending" | "Failed")  to release
```

Rules:
- A claim is atomic. A second claim on a leased request is refused with 409 (E2-4).
- `heartbeat` never extends a lease. It only updates `agent_sessions.last_heartbeat_at` and `job_attempts.heartbeat_at`.
- `renew_lease` needs the current lease token and fencing epoch. It moves `leases.expires_at` forward by the lease TTL (`SBE_LEASE_MINUTES`, default 15, 1 to 240). Renewal is refused after the total cap `SBE_LEASE_MAX_HOURS` (proposed default 2) counted from the claim. A stale epoch is refused.
- An idle Cursor IDE sends nothing, so its lease expires and the request goes back to Pending. The platform does not assume background heartbeats.
- Every fenced write (`report_progress`, `renew_lease`, `submit_code_diff`, `update_request_status`) checks the fencing epoch, so a late write from an old attempt is refused.
- Retry limit per request: `SBE_MAX_ATTEMPTS` (default 3, claims). Open item O-9 covers the different validation-retry limit in `decisions.md`.

Stage B rules that still apply: expired claims return to Pending (or Failed at the attempt limit), and the workspace is removed on release, expiry and failure.

### 3.1 Release

There is no separate `release_lease` tool. Release is `update_request_status` with `Pending`, which already exists and already removes the workspace. Adding a tool needs a review (skill rule), so this is the default. Open item O-6.

## 4. Progress, diff submission and live update (E.7, E.8, E.17)

- **Progress.** `report_progress` takes a 1 to 200 character message (existing `MAX_PROGRESS_CHARS`) and an optional percent. It writes `request.progress` with a payload of at most 2048 bytes (existing `PAYLOAD_LIMIT_BYTES`). No code, no secrets.
- **Diff.** The agent never sends diff text. The platform stages the clone, reads the changes itself, and checks them:
  - every changed path is inside the stack `source_dir` (E6-2; the full check is Stage F.1);
  - at most 200 changed files (existing `MAX_CHANGED_FILES`);
  - the patch is at most 200 KiB (existing `DIFF_LIMIT_BYTES`);
  - excluded file types (section 5.2) are not in the change.
- **Storage.** The patch goes to `work/_diffs/` (E8-1). A `code_revisions` row records sequence, base ref, changed files, `diff_sha256` and validation status. Patch text is not in the database.
- **Validation (contract only).** Until Stage F exists, a stub validator returns configured results. The response is `accepted` (state `CodeReady`) or `validation_failed` with the structured error list from F10-1. A resubmission creates the next `code_revisions` sequence number, and earlier revisions stay (E17-2). Retry limit and minimum interval are enforced here (E17-3; values in open item O-9).
- **Live update.** `request.diff_submitted` goes to SSE (Stage B.7). The event carries the summary only (E8-2, E8-3).

## 5. Disposable workspace (E.5, E.13, E.14, E.18)

### 5.1 Path mapping

- `work/` is a Docker bind mount, so Cursor on the Windows host sees the same folder.
- The claim response returns the workspace name and the host-relative path `work/<name>`. The container path stays internal.
- `SBE_WORKSPACE_HOST_ROOT` (new, proposed) is used only to build the host path in the response.
- A workspace name containing `..`, an absolute path, or a symlink is refused (E13-2).

### 5.2 Sanitized source

- The workspace is made from `git archive` of the base commit. It goes into a new directory with its own repository holding exactly one commit. Upstream history is not copied (E14-1).
- Excluded: `.env*` (except `.example`), `*.tfstate`, `*.tfstate.*`, `.terraform/`, `*.tfplan`, `*.tfvars` (except `.example`), and any file matching the secret deny patterns. Excluded items are logged by name only (E14-2, E14-3).
- The base branch (`base_ref`) and base commit (`base_commit_sha`) are recorded on the job attempt at claim (E13-3). The recorded commit equals the snapshot commit (T-E13-03).

### 5.3 Cleanup and history

- Release, expiry and failure remove the workspace directory only. Removal keeps the Windows read-only Git object retry (Stage A fix).
- Startup reconciliation removes workspaces that have no live lease (E5-2).
- `work/_diffs/` files and `code_revisions` rows are never removed by cleanup, release, expiry, restart or retry (E18-1, E18-2).

## 6. Tool list (E0-2)

Source: `api/app/mcp_server.py` on the D.7 checkpoint. Limits are the values in code where they exist. Values marked **proposed** are new and need owner review.

The phase file and the `mcp-cursor-tools` skill say "seven" existing tools. The code registers 13. The seven in the skill's built list are `server_status`, `list_pending_requests`, `claim_request`, `get_request_configuration`, `submit_code_diff`, `update_request_status` and `get_terraform_schema`. The other six were added in Stage B.5 and D (`heartbeat`, `report_progress`, `get_project_context`, `create_request_from_cursor`, `get_aws_inventory`, `get_deployment_result`). All 13 are reused in this design.

### 6.1 Reused (already in code)

| Tool | Input (limits) | Output | Change in Stage E |
|---|---|---|---|
| `server_status` | none | `{server, status}` | none |
| `list_pending_requests` | none (session project) | list of request summaries; **proposed** max 50 items | scope from session |
| `claim_request` | `request_id` (pattern `req-[a-z0-9][a-z0-9-]{0,58}`); `holder` (1 to 64 chars) today | summary, `lease_token` (once), `lease_expires_at`, `workspace` | `holder` replaced by the session; adds `fencing_epoch`, host path, base commit (E13-1, E13-3) |
| `get_request_configuration` | `request_id`, `lease_token` | `request_id`, `target_id`, `configuration` | adds stack `source_dir` (E4-2) |
| `heartbeat` | `request_id`, `lease_token` | summary, `lease_expires_at` | session timestamp only; never extends the lease (E7-2) |
| `report_progress` | `request_id`, `lease_token`, `message` (1 to 200 chars), `percent` (**proposed** 0 to 100, optional) | summary, `recorded` | none; payload at most 2048 bytes |
| `get_project_context` | `project_slug` (must match session) | active targets (restricted marked), enabled resource types | adds stacks (`source_dir`, branch) and repository reference; no state, account IDs or ARNs (E4-1) |
| `create_request_from_cursor` (phase name: `create_request`) | `project_slug`, `holder` (1 to 64 chars), `target_key` (1 to 64), `operation` (`create`/`modify`), `resource_type` (3 to 128), `summary` (3 to 200), `configuration` (object), `idempotency_key` (8 to 128 chars) | `code`, `state`, `origin` = `cursor`, `target_key`, `created` | `holder` replaced by the session; same rules as dashboard (E3-1) |
| `get_aws_inventory` | `project_slug`, `target_key`, `resource_type` (optional) | sanitized items: names, identifiers, types, addresses, three status fields; no attributes, account references or regions | not used by the E flow; read-only |
| `get_deployment_result` | `request_id` | `NotConfigured` error until Stage G | none; Stage G |
| `get_terraform_schema` | `resource_type` (enabled types only) | form definition from the pinned provider snapshot | none; see O-1 for the HashiCorp server |
| `update_request_status` | `request_id`, `lease_token`, `target_state` (`Pending` or `Failed`) | summary | used for release (3.1) |
| `submit_code_diff` | `request_id`, `lease_token` (no diff text) | summary, `changed_files` (at most 200), `diff_ref`; **added:** revision sequence, validation status, structured errors | adds sequence, stub validator contract, path and size checks (E6-2, E17-1) |

### 6.2 New in Stage E

| Tool | Input (limits, proposed) | Output | Notes |
|---|---|---|---|
| `register_agent` | `enrollment_code` (**proposed** 16 to 128 chars), `holder` (1 to 64 chars, same pattern as today), `execution_mode` (only `manual_ide`) | `session_credential` (once), `session_id`, `project_slug`, `expires_at` | Needs bearer token and enrollment code (E12-2). Refused and audited without a valid code (E12-1, T-E12-01). |
| `renew_lease` | `request_id`, `lease_token`, `fencing_epoch` (integer, at least 1) | `lease_expires_at`, `cap_expires_at` (claim time plus `SBE_LEASE_MAX_HOURS`) | Extends by the lease TTL only (E16-1). Refused on stale epoch or after cap (E16-2). |

### 6.3 Not added

| Name in phase file | Decision |
|---|---|
| `create_request` | Same tool as `create_request_from_cursor`. The existing name is kept so the simulated tests keep working (open item O-6). |
| `release_lease` | Not added. Release is `update_request_status` with `Pending` (3.1). |

### 6.4 Admin actions (not MCP tools)

Enrollment creation, enrollment listing, session revocation and the E.20 status view are dashboard and API actions for a project admin. No agent can call them through MCP.

### 6.5 Output and error rules (all tools)

- Input and output are JSON with a schema. Unknown fields are rejected (skill rule).
- Errors are safe text. They never contain a lease token, session credential, enrollment code, source URL, local path or secret.
- Every call writes one `work/_activity.log` line and, when the database is configured, an audit row, with the tool name, request id, holder and outcome.

## 7. Migration plan `0005_stage_e_cursor` (E0-3)

Not created in this task. The file goes to `api/migrations/versions/0005_stage_e_cursor.py` when the owner approves code.

- Revision: `0005_stage_e_cursor`. Down revision: `0004b` (verified head: `0001_baseline` -> `0002` -> `0003` -> `0004` -> `0004a` -> `0004b`).
- Follows the one-migration-per-stage rule and the Stage D note that a new migration must grant to `sbe_app`.

### 7.1 New table `agent_enrollments`

| Column | Type | Rule |
|---|---|---|
| `id` | uuid, default `gen_random_uuid()` | primary key |
| `project_id` | uuid, not null | FK `projects.id`; unique `(id, project_id)` |
| `code_digest` | varchar(64), not null, unique | SHA-256 hex; `char_length = 64` check. Plain code never stored. |
| `status` | varchar(16), not null | `open`, `used`, `revoked`; check constraint |
| `created_by` | uuid, not null | FK `users.id` (project admin) |
| `created_at` | timestamptz, default `now()` | |
| `expires_at` | timestamptz, not null | `created_at + 24 h` |
| `used_at` | timestamptz, null | set once, atomically |
| `used_by_session_id` | uuid, null | composite FK `(agent_sessions.id, project_id)`; required when `used_at` is set |

Index on `(project_id, status)`. Runtime role: `SELECT, INSERT, UPDATE`, no `DELETE`.

### 7.2 Changes to `agent_sessions`

| Column | Type | Rule |
|---|---|---|
| `expires_at` | timestamptz | added nullable, backfilled to `created_at + 12 h` for existing rows, then `NOT NULL` |
| `revoked_at` | timestamptz, null | set on admin revocation |
| `revoked_reason` | varchar(64), null | `admin_revoked` or `expired`; check `revoked_at IS NULL OR revoked_reason IS NOT NULL` |
| `credential_digest` | varchar(64), null | **not in the phase file's E0-3 list; added here.** SHA-256 of the session credential (E1-1). Nullable for old rows; required for new sessions; partial unique index where not null. |
| `enrollment_id` | uuid, null | **proposed**, not in E0-3. Links a session to its enrollment for audit. Composite FK to `agent_enrollments`. |

Unchanged: `status` (`active`, `lost`, `closed`), `execution_mode` (`manual_ide`, `background_agent`), and `ck_agent_sessions_ended_matches_status`.

### 7.3 Changes to `job_attempts`

| Column | Type | Rule |
|---|---|---|
| `base_ref` | varchar(120), null | branch name at claim (E13-3) |
| `base_commit_sha` | varchar(40), null | 40 lowercase hex characters (check); NULL for attempts before 0005 |

`code_revisions.base_ref` already exists from Stage B and is not changed.

### 7.4 Event types (`ck_platform_events_event_type`)

Replace the CHECK constraint, the same way `0004a` did. The new list is every value already in the constraint after `0004a`, plus:
- `agent.revoked` (E.12, E.20)
- `lease.renewed` (E.16)

`inventory.updated` from `0004a` must stay in the list. The phase file's "event types unchanged except ..." means "unchanged apart from the two additions, and keeping 0004a's addition". Downgrade follows the `0004a` pattern: the old list is re-added `NOT VALID`, because `platform_events` is append-only.

### 7.5 Not changed

`requests`, `leases` (its `expires_at` and `fencing_epoch` already exist), `code_revisions`, `audit_events` (the `denied` outcome already exists), `request_events`.

### 7.6 Checks before the file is written

- The `tests/db/test_migration_roundtrip.py` suite runs up and down.
- The `sbe_app` grants match the new tables.
- The head is verified again at the time of writing, because another migration may land first.

## 8. Stage E tasks this design covers

| Phase item | Covered in section |
|---|---|
| E0-1 agent registration, session credential, project scope, claim and lease, progress, diff submission, manual and background modes | 1, 2, 3, 4, 5, 10 |
| E0-2 tool list and limits | 6 |
| E0-3 migration plan | 7 |
| E1, E2, E3, E4 | 1, 3, 6 |
| E5, E6 | 5, 4 |
| E7, E8, E9 | 3, 4, 10 |
| E12 to E20 | 1, 3, 4, 5, 6 |
| E21 (HashiCorp Terraform MCP) | 9 (open, O-1) |

Test IDs stay in the phase file. This document does not change them.

## 9. Owner decisions that are still open

These are not decided here. Each needs an owner or Tech Lead answer before the related code starts.

| ID | Item | Why it is open |
|---|---|---|
| **O-1** | **HashiCorp Terraform MCP image approval (E.21). Stop-and-ask point for Stage E.** Owner must approve the image source (official HashiCorp Docker Hub image), the pinned tag (verified against the official reference for that release), and the `--toolsets registry` setting. No `latest`, no `terraform` toolset, no `TFE_TOKEN`, no `ENABLE_TF_OPERATIONS`. | Phase E.21 lists it as an owner addition, but `decisions.md` (MCP section) records it as "Optional, not adopted". The owner must say which applies. Until approved, no E.21 code and no `terraform` entry in `.cursor/mcp.json`. |
| **O-2** | **Cursor data-sharing question.** May SBE Terraform source be sent to Cursor AI models? | Conflicting records. `docs/design/cursor-data-sharing.md` says the five conditions are not met (personal account, Privacy Mode not enforced, client contract unconfirmed). `docs/decisions.md` (section "Cursor use with SBE code") records an owner statement that the personal setup is approved and company approvals are in place, and that Claude has not seen the documents. The owner must reconcile these in writing. Until then, the real Cursor tests use sanitized sample code (`tests/fixtures/`). |
| **O-3** | **Production deployment approval stays in Stage G.** Proposed rule: nothing in Stage E approves a deployment. Stage E stores no approval records. | Stated in phase E.15-2 "by policy". Kept visible for owner confirmation, not treated as decided here. |
| O-4 | Session credential transport: tool argument (a) or HTTP header (b), section 2. | Affects the agent's chat context and the owner's setup steps. |
| O-5 | Lease rule for a lost session. Phase E7-3 says a lost session's lease expires at the heartbeat timeout. Stage B.6 (status.md) says a lost session keeps the claim until lease expiry. | The two rules conflict. This design keeps the Stage B rule unless the owner changes it. |
| O-6 | Tool naming: `create_request` (phase) or `create_request_from_cursor` (code). No `release_lease` tool, release uses `update_request_status`. | Naming and tool-count decision. Default: keep the code names. |
| O-7 | Keep `SBE_MCP_PROJECTS` as an extra cap, or remove it once session scope exists. | Affects the Stage B env-based scope. |
| O-8 | Shared bearer token plus per-agent session (current plan). The phase file's "Pending (owner)" still lists this as a question. | `decisions.md` (28 Dec) records it as decided. The phase file should be updated or the owner should confirm. |
| O-9 | Retry values. `decisions.md` provisional values are 5 validation attempts and 30 s minimum interval (F10-2). Code default `SBE_MAX_ATTEMPTS` is 3 claims. | Different concepts; the owner should confirm the E17-3 values. |
| O-10 | Enrollment code length and format (section 6.2 proposes 16 to 128 characters). Lease cap default 2 h and `percent` range (proposed) need owner review. | Proposed values only. |
| O-11 | `background_not_configured` (phase E.20) is a status label. The stored mode is `background_agent`. | Naming only. Default: label in the UI, mode in the database. |

Also noted for the Tech Lead, not for the owner: `.claude/skills/mcp-cursor-tools/SKILL.md` lists six tools as "not built" that are now built (`get_project_context`, `get_aws_inventory`, `heartbeat`, `report_progress`, `create_request_from_cursor`, `get_deployment_result`). That skill should be refreshed when Stage E code starts. This task does not edit it.

## 10. Execution modes (E.9, E.20)

- `manual_ide` is the only mode that runs in Stage E. The owner starts the Cursor agent by hand, and the mode is recorded on `jobs`, `agent_sessions` and `request_events` (existing columns).
- `background_agent` has a `BackgroundExecutor` interface whose implementation returns `NotConfigured`. A background request stays `queued` with the reason `NotConfigured`. Nothing starts an agent automatically.
- Connection status shown on the dashboard, derived from session, lease and attempt rows (E.20):
  - `connected`: session active, heartbeat within timeout, no lease;
  - `busy`: active lease;
  - `disconnected`: session lost, or no heartbeat within timeout;
  - `failed`: session or last attempt failed;
  - `background_not_configured`: background mode (O-11).
  Updates arrive through SSE (`agent.connected`, `agent.closed`, `agent.lost`, `agent.revoked`).

## 11. Simulated and real tests

- Simulated tests (pytest marker `simulated`) use the Stage C simulated MCP client. They run in the default test run.
- Real tests (marker `cursor_real`) are skipped in CI and the default run. They run only after the owner confirms the Cursor setup (E.11, E21-8, T-E-real-01 to 04).
- `status.md` records simulated and real results in separate rows. Simulation is never reported as completed Cursor integration.
