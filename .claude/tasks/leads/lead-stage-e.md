# Lead brief: Stage E (Cursor and MCP), full-stack lead

Status: brief only, no code started. Written 29 Dec 2026 against origin/main `87a29b8`.
Lead definition: `.claude/agents/team-lead-stage-e.md`. Reports to: Senior Tech Lead (coordinator).
Integration branch: `int/stage-e`. It does not exist yet; the coordinator creates it from origin/main at go.

## 1. Scope

- Phase file: `.claude/tasks/02e-stage-e-cursor-integration.md` (E.0 to E.24, SEC-E1 to SEC-E3).
- Acceptance IDs (counted from the phase file): **87 task IDs** (E0-1 to E23-3 plus SEC-E1 to SEC-E3; 3 ticked) and **64 test IDs** (T-E1-01 to T-E23-02, plus T-E-real-01 to 04).
- On origin/main (ancestor check): E.0 design, E.12 enrollment, E.13 path mapping, E.14 sanitizer, E.16 lease fencing, E.17 feedback contract, E.19 fixtures, E.20 status labels, E.21 HashiCorp MCP (`ffb053a`), E.frontend (`769b3b1`, fix `233a076`), E23 session core and arg guard, E23 xfail, workspace lifecycle, context tools, schema sync (`376a529`, via `87a29b8`), E.backend migration (`3bdc076`; head is `0006_stage_e_cursor`).
- Not on main: E.22 (no code, no T-E22 tests); E.6 and E.15 scope and approval tests (no T-E6 or T-E15 test exists); E21-6 Terraform MCP rules (absent from `.cursor/rules/sbe-platform.mdc`); E21-7 `docs/setup/cursor-mcp.md` (absent); the E.20 API tests T-E20-01 to 04 (no test carries these IDs); E.11 and T-E-real-01 to 04 (owner).
- Contradictions to fix in the phase file, not in code: it says Stage E uses migration `0005` only, but main has `0006_stage_e_cursor` (E.backend). Its E21-5 names `scripts/check-terraform-mcp.sh`, but main has `scripts/check-hashicorp-mcp.sh`. Most checkboxes are unticked although the code is on main. TEAMS.md section 5 ("nothing merged") is out of date.

## 2. Owned files

The lead may change only:
- `api/app/services/`: `agent_enrollment.py`, `agent_session_auth.py`, `agent_sessions.py`, `cursor_context.py`, `project_context.py`, `workspace_paths.py`, `background_executor.py`, `mcp_arg_guard.py`
- `api/app/domain/`: `submission_rules.py`, `agent_source.py`, `lease_fencing.py`, `leases.py`, `source_sanitizer.py`, and new `import_config_rules.py` (E.22)
- `api/app/routers/agent_enrollments_api.py`
- Tests: `api/tests/**/test_stage_e_*.py`, `test_agent_*.py`, `test_mcp_session_binding.py`, `test_mcp_secret_refusal.py`, `test_hashicorp_mcp_config.py`, `test_background_executor.py`, `test_lease_lifecycle.py`, `api/tests/unit/test_submission_rules.py`, `test_agent_session_auth.py`, `test_mcp_arg_guard.py`, `test_lease_fencing.py`, `test_source_sanitizer.py`
- `.cursor/rules/sbe-platform.mdc`, `.cursor/mcp.json`, `scripts/check-hashicorp-mcp.sh`, new `docs/setup/cursor-mcp.md`, `docs/design/cursor-integration.md`, `docs/design/hashicorp-terraform-mcp.md`

Not owned (do not edit):
- **Developer-07 fix** (`web/app/**`, `web/components/**`): all E.frontend and E.20 UI sits here. The web tasks are blocked (see section 4).
- **Developer-08 fix** (`web/lib/**`, `web/e2e/**`), including `web/lib/api/client.ts`, which is shared and goes through the coordinator.
- **Developer-09 fix** (`api/app/services/request_queue.py`, `api/app/store/**`). `submit_code_diff`, `heartbeat` and `renew_lease` wiring sits in `request_queue.py`. Send a contract note to the coordinator; do not edit it.
- **Developer-10 fix** (`api/app/services/inventory.py`, `api/app/routers/inventory_api.py`, `api/app/db/inventory.py`, `api/app/domain/inventory_verification.py`, `web/app/inventory`). E.22 reads the D.12 import eligibility, read only.
- **Developer-11 fix and coordinator** (`api/app/db/schema.py`, `api/migrations/**`). This brief adds no migration.
- Coordinator only, by contract note: `api/app/mcp_server.py`, `api/app/services/workspace.py`, `api/app/main.py`, `api/app/config.py`.
- Developers 05 and 06 (`mustfix` branches) are already on main and have no open files.

How the lead avoids them: before each commit, run `git diff --name-only origin/main...HEAD` and check every path against this list. Any path outside the list stops the work and goes to the coordinator.

## 3. First three tasks (in order)

1. **Submit scope and no-approval rules (E.6, E.15, E21-6).** Extend `submission_rules.py`: every changed file inside the stack directory (E6-2 minimal check), size limit (existing `diff_too_large`), and a valid lease submits without an approval step (E15-1, E15-2). Update the wording in `sbe-platform.mdc` (E6-1, E15-1, E21-6: no provider upgrade, no HCP Terraform, follow the lock file). Tests: T-E6-01 (change outside the stack refused), T-E6-02 (oversize refused), T-E15-01 (submit without approval succeeds for the claiming session), T-E15-02 (no valid lease refused), T-E21-03 (rule text check). Wiring into the MCP submit path needs the contract note in section 2.
2. **Import configuration refusals (E.22).** New `import_config_rules.py`: an import block for an item that is not import-eligible (D.12, on main) is refused; a change to `.terraform.lock.hcl` or to a provider or module version is refused (E21-4). Tests: T-E22-01 (non-eligible import refused), T-E22-02 (lock-file pin kept), in `api/tests/unit/test_stage_e_import_config.py`. No platform-written Terraform.
3. **Terraform MCP health and setup (E21-5, E21-7, E21-8).** Check `scripts/check-hashicorp-mcp.sh` against E21-5: registry tools present, no `terraform`-toolset tools, prints names only, no token. Write `docs/setup/cursor-mcp.md` (pinned tag, `--toolsets registry`, `${env:...}` references only). Tests: T-E21-01 and T-E21-02 in `api/tests/contract/test_hashicorp_mcp_config.py`. Only the local Docker image with its approved digest is used. No Cursor, AWS or GitHub call. The phase-file name is corrected by the Project Manager, not by renaming the script.

## 4. Gates (owner or coordinator decisions)

- **E11 (owner):** real Cursor run (E.11, T-E-real-01 to 04) and the owner's approval of the Cursor MCP config change for the E23 test (TEAMS section 8). Until then, nothing reaches real Cursor and the stage stays "built, awaiting real test".
- **Data sharing (owner, decisions.md "Owner decisions: HashiCorp MCP, data sharing..." item 2):** written reconciliation. Until then only sanitized sample source is used with Cursor. Blocks E11.
- **E21-3 (owner, before the real test):** confirm the tool list of the pinned image (1.2.0, digest in decisions item 13). The image itself is approved.
- **E.backend migration (owner, TEAMS section 8):** `3bdc076` is already on main, and no approval is recorded in decisions.md. Coordinator to record it. Does not block tasks 1 to 3.
- **Migration naming:** main has `0005_stage_e_cursor` and `0006_stage_e_cursor`. Phase file and decisions.md disagree. Project Manager with owner. Blocks Stage F's number (see the Stage F brief).
- **Web (coordinator):** E's UI tasks wait for developer-07 to merge and for the coordinator to release `web/app/agents`, `web/app/integrations` and `web/components/agent-*`.
- Closed, no action: E23 transport (decisions.md HashiCorp section item 3; architect-review item 18); shared token with enrollment codes (Stage E pilot access row, 28 Dec).

## 5. Start conditions

- The owner says go, and the coordinator creates `int/stage-e` from origin/main (at least `87a29b8`).
- Tasks 1 to 3 need no migration and no owner gate. Task 1's MCP wiring needs the contract note; without it, task 1 stops at the domain and test level.
- Nothing starts on `request_queue.py` or `store/` until developer-09 has merged.

## 6. Parallel plan

- Tasks 1, 2 and 3 run in parallel. Task 2 is a new file, so it does not touch `submission_rules.py`, which task 1 edits.
- Stage F and Stage K leads run in parallel. Neither edits an E-owned file.
- E's web tasks run only after developer-07 and developer-08 merge.
- E11 (owner) runs alone, after all simulated tests pass.

## 7. Reporting

- Report to the Senior Tech Lead (coordinator) in at most 10 lines per batch: task IDs done, tests run, blockers.
- Merge only into `int/stage-e`, with `--no-ff`. Never merge into `main` or `int/project`, never push, never delete branches.
- Named seats (`senior-developer-stage-e-01` to `05`, `developer-stage-e-01`, `02`) are planned, not registered (TEAMS section 7). Use only registered agent types, and report the gap to the coordinator.
