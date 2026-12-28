# Phase M2: request queue, disposable clone, Cursor over MCP

Goal: Cursor (operator-started, on the owner's laptop) claims a request, edits only a disposable clone, and returns a diff that the portal shows.
Blocked by: M1 exit check.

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
