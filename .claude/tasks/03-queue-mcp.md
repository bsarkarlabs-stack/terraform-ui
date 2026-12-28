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

- [ ] T-2.1 Request state machine (Pending, Claimed, CodeReady, NeedsCorrection, Validated, Failed, Completed, Rejected) with allowed transitions in code and tests
- [ ] T-2.2 Lease: claim returns lease token and expiry; renew; expiry returns request to Pending
- [ ] T-2.3 Backend creates a disposable clone per request in a temp folder (`~/.sbe-platform/work/<request-id>`); clone path comes from the lease only
- [ ] T-2.4 Clone deleted on success and on failure (try/finally) and on lease expiry sweep
- [ ] T-2.5 MCP server mounted in `api` at `/mcp`; bearer token from env var `SBE_MCP_TOKEN`
- [ ] T-2.6 MCP tools (see skill `mcp-cursor-tools`): list, claim, get configuration, get project context, get inventory, get schema, submit diff, update status, get result
- [ ] T-2.7 `submit_code_diff` stores the diff as a file reference; does not commit
- [ ] T-2.8 Diff view in web: file list, before and after, status
- [ ] T-2.9 Project rules file for Cursor (`.cursor/rules/` in the source repo, or in the platform repo) that tells the agent: edit only the clone, one stack per request, no workflow edits, no secrets
- [ ] T-2.10 `.cursor/mcp.json` example with `${env:SBE_MCP_TOKEN}` (no token in file)
- [ ] T-2.11 Manual: Cursor connects to MCP on the installed version (record result; see risk on header auth)

## Tests

- [ ] T2-01 Claim succeeds; second claim refused until lease expiry
- [ ] T2-02 Lease expiry returns request to Pending
- [ ] T2-03 `submit_code_diff` with expired lease refused
- [ ] T2-04 MCP call without token: 401
- [ ] T2-05 Tool call for another project's request refused
- [ ] T2-06 Clone removed after success and failure
- [ ] T2-07 Tools cannot read or write outside the clone path
- [ ] T2-08 Cursor header auth works on the installed Cursor version (manual)
- [ ] S-04 Project A user cannot read or claim project B requests

## Done when

All T2 tests pass; diff for a test request visible in the portal; `/security-review` run (MCP is an attack surface).

## Log

(date, test ID, result, note)
- 2026-12-28, step 1 (pure rules, T2-01..T2-03 parts, 14 tests): pass. Commit `70079b6`.
- 2026-12-28, step 3 (T2-04 and fail-closed): pass, 6 contract tests in `api/tests/contract/test_mcp_endpoint.py`. Endpoint at `/mcp/`, bearer token from `SBE_MCP_TOKEN`, no token configured means 401 for everything. DNS-rebinding protection on, allowed hosts localhost only. The MCP session manager is started in the app lifespan (Starlette does not run mounted-app lifespans). Full API suite: 54 pass; ruff and mypy strict clean.
- Not done in step 3: the first tools (step 4). Only `server_status` exists, as a reachability check.
