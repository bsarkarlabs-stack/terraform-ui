# Phase M2: request queue, disposable clone, Cursor over MCP

Goal: Cursor (operator-started, on the owner's laptop) claims a request, edits only a disposable clone, and returns a diff that the portal shows.
Blocked by: M1 exit check.

## Build plan for the test loop (owner decision, 28 Dec 2026: MCP first, test with Cursor)

Owner: test the application first; MCP server for Cursor first; Cursor features later. Flow stays on request branches, no PR for now.

Steps, in order. Each step has its tests before the next starts.

1. **Pure rules (no I/O):** request state machine (T-2.1) and lease rules (T-2.2) in `api/app/domain/`. Tests T2-01, T2-02, T2-03 against an injected clock.
2. **Store interface + in-memory store:** one interface for requests and leases; an in-memory implementation for this loop. The Postgres implementation replaces it when D3 tables are approved. Tests run against the interface.
3. **MCP server with bearer token (T-2.5, T2-04):** streamable HTTP at `/mcp`, token from `SBE_MCP_TOKEN`. Fail closed: no token configured means no MCP at all. Tests: no token 401, wrong token 401.
4. **Tools, first slice:** `list_pending_requests`, `claim_request`, `get_request_configuration`, `submit_code_diff` (stores a diff reference only; no commit), `update_request_status` (allowed transitions only). Tests T2-05 (other project refused), T2-03.
5. **Clone (T-2.3, T-2.4, T2-06):** backend creates a disposable clone for a claimed request from the configured source repo, and removes it at the end. Blocked until the source repo has content (Q-C) or a test repo is used.
6. **Cursor connection (T-2.10, T-2.11, T2-08):** owner adds `.cursor/mcp.json` on the personal Cursor setup with `${env:SBE_MCP_TOKEN}`, and confirms the connection. Manual step.

Not in this loop: validation (M3), commit and push to the source repo, PR, plan, approval, apply, Cursor background worker.

Known limits of this loop: requests live in memory and are lost on restart; identity is the local-only option D from auth.md (no real login yet). Both are replaced before any use outside the laptop.

## Scope

- In: request states and leases, backend-created clone, MCP tools, diff view.
- Out: validation rules (M3), commit and PR (M4), any AWS call beyond M1 read-only.

## Tasks

- [x] T-2.1 Request state machine (Pending, Claimed, CodeReady, NeedsCorrection, Validated, Failed, Completed, Rejected) with allowed transitions in code and tests
- [x] T-2.2 Lease: claim returns lease token and expiry; expiry returns request to Pending (renew is in the domain rules, not a tool yet)
- [x] T-2.3 Backend creates a disposable clone per request at `<SBE_WORK_DIR>/<request-id>` (container: `/var/lib/sbe/work`, bind-mounted to `./work` on the laptop so Cursor can open it). The folder name comes from the lease only; the id must match a strict pattern
- [x] T-2.4 Clone deleted on release, on Failed, on failed clone, and on lease expiry sweep. Windows read-only git objects are handled. (Clone kept after CodeReady until validation M3 exists.)
- [x] T-2.5 MCP server mounted in `api` at `/mcp`; bearer token from env var `SBE_MCP_TOKEN`
- [~] T-2.6 MCP tools: DONE list_pending_requests, claim_request, get_request_configuration, submit_code_diff, update_request_status. NOT YET: get project context, get inventory, get schema, get deployment result (need I-2 and the dynamic catalog)
- [x] T-2.7 `submit_code_diff` takes no diff from the agent: the backend stages the clone, reads the file list and patch, saves `_diffs/<id>.patch` and returns the reference. Nothing is committed (checked: commit count stays 1)
- [ ] T-2.8 Diff view in web: file list, before and after, status
- [x] T-2.9 Project rules file for Cursor (`.cursor/rules/` in the source repo, or in the platform repo) that tells the agent: edit only the clone, one stack per request, no workflow edits, no secrets
- [x] T-2.10 `.cursor/mcp.json` with `Authorization: Bearer ${env:SBE_MCP_TOKEN}` (no token in file)
- [ ] T-2.11 Manual: Cursor connects to MCP on the installed version (record result; see risk on header auth)

## Tests

- [x] T2-01 Claim succeeds; second claim refused until lease expiry (unit)
- [x] T2-02 Lease expiry returns request to Pending (unit, injected clock)
- [x] T2-03 `submit_code_diff` with expired lease refused (unit)
- [ ] T2-04 MCP call without token: 401
- [x] T2-05 Tool call for another project's request refused, same text as unknown id (unit and MCP contract)
- [x] T2-06 Clone removed on release, failure, and failed clone (MCP contract with a real local git repo)
- [x] T2-07 Changed-file paths outside the clone and inside .git are refused; request ids cannot form a path (unit)
- [ ] T2-08 Cursor header auth works on the installed Cursor version (manual)
- [ ] S-04 Project A user cannot read or claim project B requests

## Done when

All T2 tests pass; diff for a test request visible in the portal; `/security-review` run (MCP is an attack surface).

## Log

(date, test ID, result, note)
- 2026-12-28, step 1 (pure rules, T2-01..T2-03 parts, 14 tests): pass. Commit `70079b6`.
- 2026-12-28, step 3 (T2-04 and fail-closed): pass, 6 contract tests in `api/tests/contract/test_mcp_endpoint.py`. Endpoint at `/mcp/`, bearer token from `SBE_MCP_TOKEN`, no token configured means 401 for everything. DNS-rebinding protection on, allowed hosts localhost only. The MCP session manager is started in the app lifespan (Starlette does not run mounted-app lifespans). Full API suite: 54 pass; ruff and mypy strict clean.
- Not done in step 3: the first tools (step 4). Only `server_status` exists, as a reachability check.
