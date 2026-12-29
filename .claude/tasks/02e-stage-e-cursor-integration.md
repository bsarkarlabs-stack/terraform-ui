# Phase 02e: Stage E Cursor IDE integration (plan)

Status: **planned, not started.** Starts after Stage D passes.
E.0 status: E.0 design drafted, awaiting Tech Lead and owner review; no code started. Design: [docs/design/cursor-integration.md](../../docs/design/cursor-integration.md).
Source: architecture section 17.13 (revised roadmap), phases [03-queue-mcp.md](03-queue-mcp.md) and the MCP rules in `.claude/skills/mcp-cursor-tools/`.
Owner direction (28 Dec 2026): Stage E is the real Cursor connection. Connection-dependent tasks stay **pending** until the owner has set up Cursor and confirmed it. Simulation is never reported as completed Cursor integration.

## Rules agreed for this stage

1. **Cursor Agent makes every Terraform change.** The platform never writes HCL. It only stores what the agent submits as a diff, checks the path, and passes the request on.
2. **One MCP server, extended, not replaced.** The existing seven tools stay. New tools are added only where B.4 and B.5 did not already cover them.
3. **Agent identity is per project.** The shared `SBE_MCP_TOKEN` only lets a client reach the MCP endpoint. Each agent then registers and receives its own session credential. Only a digest of that credential is stored. Every tool checks project scope on each call.
4. **Manual IDE execution now.** The owner starts the Cursor agent by hand. The execution mode is recorded on each job, and a background executor interface exists but returns `NotConfigured`. MCP never starts Cursor.
5. **No real credentials, no real Cursor calls from automated tests.** Tests use the simulated MCP client from Stage C. Real Cursor tests are marked `cursor_real` and run only when the owner confirms the setup.
6. **The source repository is read, not written.** Agents work in a disposable clone of the stack. Commits do not happen in this stage.

## Owner inputs needed before real tests

- Cursor is open on the `terraform-ui` folder (not `sbe-terraform-source`), and the `sbe-infrastructure` MCP shows 7+ tools as connected.
- The MCP token is in the Windows user environment (`SBE_MCP_TOKEN`), and Cursor can send it as a bearer header. If it cannot, stop and report; do not switch to an unauthenticated endpoint.
- The owner runs the real tests and reports the result.

## Tasks

### E.0 Documentation
- [x] E0-1 `docs/design/cursor-integration.md`: agent registration, session credential, project scope per tool, claim and lease flow, progress, diff submission, manual and background modes.
- [x] E0-2 Tool list (final) and input and output limits per tool, with the existing seven tools marked as reused.
- [x] E0-3 Migration `0005_stage_e_cursor` (Stage D uses `0004_discovery`, so E uses `0005` and F uses `0006`; the head at the time is verified first): table `agent_enrollments`; `agent_sessions` gets `expires_at`, `revoked_at`, `revoked_reason`, and `credential_digest` (needed by E1-1; added at design review); `job_attempts` gets `base_ref` and `base_commit_sha`. Design: [cursor-integration.md](../../docs/design/cursor-integration.md) section 7. Event types unchanged in this stage except `agent.revoked`, `lease.renewed`.

### E.1 Agent registration and authentication
- [ ] E1-1 `register_agent` tool: creates or reuses an `agents` row for the project and an `agent_sessions` row (execution mode `manual_ide`). Returns a session credential once. Only its SHA-256 digest is stored.
- [ ] E1-2 Every tool requires the MCP bearer token plus a valid session credential. A credential for project A cannot touch project B.
- [ ] E1-3 Denied calls are audited with the outcome `denied`. No credential or token value is written to the audit row or to `work/_activity.log`.
- [ ] E1-4 Tests: T-E1-01 call without token → 401; T-E1-02 credential from project A on project B → refused and audited; T-E1-03 credential digest only in DB (no plain value in any table or log).

### E.2 Dashboard to Cursor workflow
- [ ] E2-1 Dashboard request (Stage C) creates a `requests` row (origin `dashboard`) and a queued `jobs` row (execution mode `manual_ide`).
- [ ] E2-2 Agent calls `list_pending_requests`, then `claim_request`. The claim is atomic (Stage B.4) and returns the lease.
- [ ] E2-3 Agent calls `get_request_configuration`, edits the workspace, and calls `submit_code_diff`. The request moves to `CodeReady`.
- [ ] E2-4 Tests (simulated client): T-E2-01 full flow reaches `CodeReady`; T-E2-02 second agent claim refused with 409; T-E2-03 claim by a non-scoped agent refused.

### E.3 Cursor to dashboard workflow
- [ ] E3-1 `create_request` tool, origin `cursor`, created by the agent's session. Same validation and idempotency rules as the dashboard.
- [ ] E3-2 The request appears in the dashboard list with origin `cursor` and the agent name (Stage C shows it).
- [ ] E3-3 Tests: T-E3-01 cursor-origin request created and visible to project members only; T-E3-02 duplicate create with the same idempotency key returns the same request.

### E.4 Stack context
- [ ] E4-1 `get_project_context` returns the project's targets, stacks (source directory and branch), and repository reference from Stage D's Terraform source discovery. No state contents, no account IDs, no ARNs.
- [ ] E4-2 `get_request_configuration` returns the stack directory for the request. The agent may change only files under it.
- [ ] E4-3 Tests: T-E4-01 context contains only the caller's project; T-E4-02 response has no state or secret-looking values (checked by the existing redaction test list).

### E.5 Disposable workspace
- [ ] E5-1 Claim creates a fresh clone under `work/<workspace>`. Release, expiry and failure remove it. Removal retries for read-only Git objects on Windows (already fixed in Stage A).
- [ ] E5-2 Startup reconciliation removes workspaces that have no live lease.
- [ ] E5-3 Tests: T-E5-01 workspace removed on release; T-E5-02 orphan workspace removed at startup.

### E.6 Code change rules for the agent
- [ ] E6-1 Update `.cursor/rules/sbe-platform.mdc`: edit only the stack directory; no provider or backend blocks; no secrets or ARNs; no commit, no push. After an authorized claim, the agent completes the change and submits without repeated owner approval (E.15). Production approval remains in Stage G.
- [ ] E6-2 `submit_code_diff` checks that every changed file is inside the stack directory (a minimal check here; the full check is Stage F.1) and that the diff is under the size limit from Stage C.
- [ ] E6-3 Tests: T-E6-01 change outside the stack directory refused; T-E6-02 oversize diff refused.

### E.7 Progress, heartbeat and lease recovery
- [ ] E7-1 `heartbeat` and `report_progress` tools. Each updates `agent_sessions.last_heartbeat_at` and the attempt, and writes `request.progress` events (payload limit 2048 bytes).
- [ ] E7-2 A heartbeat updates only the session timestamp. It extends a lease only when it carries the current lease token and fencing epoch, and then only through `renew_lease` (E.16). Lease expiry rules from Stage B.6 still apply.
- [ ] E7-3 Tests: T-E7-01 heartbeat keeps the session `active`; T-E7-02 no heartbeat past the timeout → session `lost`, lease expired, job back to `queued`, request to `Pending`; T-E7-03 late submit with an old fencing epoch refused.

### E.8 Diff submission and live update
- [ ] E8-1 `submit_code_diff` stores the diff under `work/_diffs/` and a `code_revisions` row (sequence, changed files, SHA-256). The patch text is not in the database.
- [ ] E8-2 Event `request.diff_submitted` goes to SSE (Stage B.7). The dashboard shows the diff summary without manual refresh.
- [ ] E8-3 Tests: T-E8-01 diff row and file written; T-E8-02 SSE event delivered after submit; T-E8-03 diff text absent from `platform_events` and `audit_events`.

### E.9 Manual and background execution
- [ ] E9-1 `execution_mode` is recorded on `jobs`, `agent_sessions` and `request_events` (already in the schema).
- [ ] E9-2 `BackgroundExecutor` interface exists. Its implementation returns `NotConfigured`. Nothing starts an agent automatically.
- [ ] E9-3 Tests: T-E9-01 background request stays `queued` with reason `NotConfigured`; T-E9-02 manual request runs the E2 flow.

### E.10 Simulated versus real
- [ ] E10-1 Pytest marker `simulated` for the simulated MCP client tests and `cursor_real` for the real tests. CI and the default test run skip `cursor_real`.
- [ ] E10-2 `status.md` lists simulated results and real results in separate rows.

### E.11 Real Cursor end-to-end (pending owner setup)
- [ ] E11-1 Owner opens `terraform-ui` in Cursor, confirms the MCP status, and gives the agent a dashboard-origin request (`req-0303` or a new one).
- [ ] E11-2 Agent claims, edits the stack directory, submits. Owner watches `work/_activity.log` and the Cursor chat.
- [ ] E11-3 Owner gives an instruction in Cursor that creates a request (cursor origin). The dashboard shows it.
- [ ] E11-4 Test results recorded in `status.md` with the owner's confirmation. Status stays **pending** until this is done.
- Tests: T-E-real-01 dashboard to Cursor to diff; T-E-real-02 Cursor to dashboard; T-E-real-03 manual stop of the agent leads to lease expiry (not a crash of the platform).

## Owner corrections (28 Dec 2026): tasks E.12 to E.21

Shared MCP token stays for the pilot. Each agent session is project-scoped, enrolled by an admin, expiring and revocable. The corrections below are tasks, with tests.

### E.12 Session lifecycle, enrollment and revocation
- [ ] E12-1 A project admin creates an enrollment code on the dashboard: single use, bound to one project, expires after 24 h. Only its SHA-256 digest is stored; the code is shown once.
- [ ] E12-2 `register_agent` needs the shared MCP token and a valid enrollment code for the project. Without one, no session is created, so an agent cannot register itself into another project.
- [ ] E12-3 A session expires after `SBE_AGENT_SESSION_HOURS` (default 12). An admin can revoke it (`status closed`, `revoked_reason`). An expired or revoked session is refused on every tool, and its lease is released.
- [ ] E12-4 Tests: T-E12-01 registration without enrollment refused and audited; T-E12-02 enrollment for project A used for project B refused; T-E12-03 enrollment used twice refused; T-E12-04 expired session refused; T-E12-05 revoked session refused and its lease released.

### E.13 Workspace path mapping and repository reference
- [ ] E13-1 The platform runs in Docker, and `work/` is a bind mount, so Cursor on the Windows host sees the same folder. The claim response returns the workspace name and the host-relative path `work/<name>`. The container path stays internal.
- [ ] E13-2 `SBE_WORKSPACE_HOST_ROOT` is used only to build the host path in the response. Any name with `..`, an absolute path or a symlink is refused.
- [ ] E13-3 At claim, the repository reference, base branch (`base_ref`) and base commit (`base_commit_sha`) are recorded on the job attempt.
- [ ] E13-4 Tests: T-E13-01 returned host path is inside `work/`; T-E13-02 traversal name refused; T-E13-03 recorded base commit equals the snapshot commit.

### E.14 Sanitized source workspace
- [ ] E14-1 The workspace is made from `git archive` of the base commit, placed in a new directory with its own single-commit repository. Upstream history is not copied.
- [ ] E14-2 Excluded: `.env*` (except `.example`), `*.tfstate`, `*.tfstate.*`, `.terraform/`, `*.tfplan`, `*.tfvars` (except `.example`), and files that match the secret deny patterns. Excluded items are logged by name only.
- [ ] E14-3 Tests: T-E14-01 excluded file types are absent in the workspace; T-E14-02 the workspace repository has exactly one commit; T-E14-03 a secret-looking file is excluded and only its name is logged.

### E.15 No per-diff owner confirmation
- [ ] E15-1 Remove the owner confirmation step from the agent rules. After an authorized claim, the agent edits and submits without repeated approval. Scope rules (E.6, E.13) and validation (Stage F) still apply.
- [ ] E15-2 Production deployment approval stays mandatory in Stage G, by policy. Nothing in Stage E approves a deployment.
- [ ] E15-3 Tests: T-E15-01 submit without any approval step succeeds for the claiming session; T-E15-02 submit by a session without a valid lease refused.

### E.16 Lease renewal and fencing
- [ ] E16-1 `renew_lease` tool: session credential, lease token and fencing epoch. It extends `leases.expires_at` by the lease TTL (15 min). A `heartbeat` alone never extends a lease.
- [ ] E16-2 Total lease duration is capped by `SBE_LEASE_MAX_HOURS` (default 2). After the cap, renewal is refused and the lease expires; the request returns to `Pending` (Stage B.6).
- [ ] E16-3 An idle Cursor IDE sends nothing, so its lease expires. The platform does not assume background heartbeats.
- [ ] E16-4 Tests: T-E16-01 renewal with current token and epoch extends the lease; T-E16-02 stale epoch refused; T-E16-03 renewal after the cap refused; T-E16-04 idle session's lease expires without renewal.

### E.17 Structured validation feedback loop (contract only)
- [ ] E17-1 `submit_code_diff` returns `accepted` (state `CodeReady`) or `validation_failed` with the structured error list from F10-1. Until Stage F exists, tests use a stub validator with configured results.
- [ ] E17-2 A resubmission creates the next `code_revisions` sequence number. Earlier revisions stay.
- [ ] E17-3 The retry limit and minimum interval from F10-2 are enforced at the MCP layer.
- [ ] E17-4 Tests (stub validator): T-E17-01 error shape; T-E17-02 resubmission creates sequence 2; T-E17-03 attempts beyond the limit refused.

### E.18 History preservation
- [ ] E18-1 Diff files in `work/_diffs/` and `code_revisions` rows are never removed by workspace cleanup, release, expiry, restart or retry.
- [ ] E18-2 Cleanup removes only the workspace directory.
- [ ] E18-3 Tests: T-E18-01 diff file and row survive workspace cleanup; T-E18-02 survive API restart; T-E18-03 `request_events` intact after disconnect and reclaim.

### E.19 Creation and modification scenarios
- [ ] E19-1 Simulated agent fixtures for: subnet creation (`aws_subnet`, create), EC2 creation (`aws_instance`, create), and a security-group port change (modify an existing `aws_security_group_rule` in a fixture stack). The catalog setting for `aws_security_group` is not changed by this task.
- [ ] E19-2 Each scenario runs claim, edit fixture, submit, `CodeReady`, with the correct changed-file list.
- [ ] E19-3 Tests: T-E19-01 subnet create; T-E19-02 EC2 create; T-E19-03 security-group port modify changes only the targeted rule block.

### E.20 Execution status
- [ ] E20-1 Status values: `manual_ide` (mode), `background_not_configured`, `connected` (session active, heartbeat within timeout, no lease), `busy` (active lease), `disconnected` (session lost, or no heartbeat within timeout), `failed` (session or last attempt failed).
- [ ] E20-2 Derived from session, lease and attempt rows. Shown on the dashboard and updated through SSE (`agent.connected`, `agent.closed`, `agent.lost`, `agent.revoked`).
- [ ] E20-3 Tests: T-E20-01 connected; T-E20-02 busy with a lease; T-E20-03 disconnected after timeout; T-E20-04 background mode shows `background_not_configured`.

### E.21 Official HashiCorp Terraform MCP (second MCP server, owner addition)

Cursor Agent uses two MCP servers, and they have separate jobs:

1. `sbe-infrastructure` (our platform): project context, AWS inventory, requests, leases, progress, diff submission.
2. `terraform` (official HashiCorp Terraform MCP): provider documentation, resource arguments, module discovery, version references.

- [ ] E21-1 Self-hosted, run from the official Docker image. Pin an exact image tag, verified during setup. Do not use `latest`.
- [ ] E21-2 Public registry only. Start the server with `--toolsets registry`. The `registry-private` and `terraform` toolsets (HCP Terraform and Terraform Enterprise) stay off. `ENABLE_TF_OPERATIONS` stays unset. No `TFE_TOKEN` is passed. HCP Terraform is not a deployment dependency, and nothing in the platform calls it.
- [ ] E21-3 The exact tool names and flags come from the official reference for the pinned release (developer.hashicorp.com/terraform/mcp-server/reference). Third-party listings name tools differently (for example `search_providers` and `get_latest_provider_version`, or `search_modules` and `get_module_details`), so the tool list is checked at setup and never assumed from a listing.
- [ ] E21-4 Version rule. Generated code must match the provider constraints in the source repo and its `.terraform.lock.hcl`. The Cursor Agent may read version information, but it must not change a provider or module version. A version change is a separate owner-approved request, never part of a normal diff. Stage F checks that `required_providers`, the lock file and module `version` lines are unchanged in a normal diff, and rejects the diff if they changed.
- [ ] E21-5 Health check. A script (`scripts/check-terraform-mcp.sh`) starts the pinned image over stdio, sends an MCP `initialize` and `tools/list`, and checks two things: the registry tools are present, and no tool from the `terraform` toolset (plan, apply, workspace, run) is present. It prints only tool names and never tokens. The Cursor MCP panel must show the server as connected.
- [ ] E21-6 Cursor rules. `.cursor/rules/sbe-platform.mdc` says: use the terraform MCP for provider docs and argument reference only; never call HCP Terraform operations; never change provider or module versions; follow the lock file; report unknown arguments back as errors instead of guessing.
- [ ] E21-0 Image approved by the owner (decisions.md item 13): hashicorp/terraform-mcp-server:1.2.0, digest sha256:bd095e2b442a2cb61255fe4db52f9e824f35d307a2044784c95d37a93f18d324. Verified 29 Dec 2026: registry toolset only, nine tools, no operation tools.
- [ ] E21-7 Configuration instructions. `docs/setup/cursor-mcp.md` (written in E.11) shows both servers in `.cursor/mcp.json`. The file contains only `${env:...}` references and no secret values. The Docker run line is written with the pinned tag and `--toolsets registry`.
- [ ] E21-8 Tests: T-E21-01 health script finds the registry tools and no `terraform`-toolset tools; T-E21-02 `.cursor/mcp.json` lists both servers and contains no literal secret (secret scan); T-E21-03 the rule file contains the no-upgrade, no-HCP and lock-file rules (text check); T-E21-04 the version-constraint check rejects a diff that changes `required_providers` or the lock file (simulated, stub-free: uses a fixture diff). T-E-real-04 (owner setup): Cursor asks the terraform MCP for `aws_instance` arguments and the answer matches the pinned provider's schema.

## Acceptance

- Simulated tests T-E1 to T-E21 pass on PostgreSQL 16 (Compose `tests` service).
- Existing tests (B and C) still pass. Ruff and mypy strict are clean.
- Real tests T-E-real-01 to 04 pass when the owner confirms. Until then Stage E is **built, awaiting real Cursor test**, and Stage F's complete end-to-end acceptance cannot close.

## Pending (owner)

- Cursor setup check (E11-1) and the real test run.
- Decision: keep one shared MCP token plus per-agent session credentials (current plan), or move to one token per agent (more setup work).
- Terraform MCP: confirm the pinned Docker image tag and the tool list for that release (E21-3) at setup, before the real test. Owner to approve the image source (official HashiCorp Docker Hub image).

## Owner direction (29 Dec 2026): tasks E.22 and E.23

### E.22 Terraform import configuration (Cursor Agent only)
**Status: NOT DONE.** No code and no tests exist for E.22. E22-1 to E22-3 are open. Stage E is not complete while E.22 is open.
- [ ] E22-1 Cursor Agent reads the existing Terraform repository, asks HashiCorp MCP for the provider documentation, and writes the resource configuration and declarative import blocks through the platform MCP. The platform writes no Terraform itself.
- [ ] E22-2 The import configuration uses only items with import eligibility eligible (D.12). Module structure, naming and provider constraints are kept.
- [ ] E22-3 Tests: T-E22-01 an import block for a non-eligible item is refused; T-E22-02 the generated configuration keeps the provider version pinned in the lock file.

### E.23 Session credential transport (no secret in model-visible content)
- [ ] E23-1 A session credential is never a tool argument and never appears in chat context. It is sent as a transport header from the client configuration, or through a trusted integration layer. Project and target authorization still applies on every tool.
- [ ] E23-2 Tests: T-E23-01 a tool call that passes a credential as an argument is refused; T-E23-02 the credential is absent from the tool schema, the audit rows and work/_activity.log.
- [ ] E23-3 Owner (29 Dec 2026, decisions.md item 18): lease tokens are sensitive credentials and never enter model-visible content. Session-bound authentication is enforced before any real Cursor integration (gate for E11).

### E.24 Credentials on the agent path (proposed, owner review pending)
Design: [secrets-and-credentials.md](../../docs/design/secrets-and-credentials.md) section 12. Nothing here is built until Stage E starts.
- [ ] SEC-E1 Agent session tokens are stored only as a SHA-256 digest, with expiry and revocation (M7).
- [ ] SEC-E2 No MCP tool output contains a secret, token or secret-reference locator field. Test: SEC-T01 on every tool response.
- [ ] SEC-E3 The Cursor workspace contains no credential, no broker output and no provider file. Test: a scan of the workspace for AWS key and GitHub token patterns finds nothing.