# Lead brief: Stage K (self-service onboarding and configuration), full-stack lead

Status: brief only, no code started. Written 29 Dec 2026 against origin/main `87a29b8`.
Lead definition: `.claude/agents/team-lead-stage-k.md`. Reports to: Senior Tech Lead (coordinator).
Integration branch: `int/stage-k`. It does not exist yet; the coordinator creates it from origin/main at go.

## 1. Scope

- Phase file: `docs/planning/02k-stage-k-onboarding.md`. Scope approved by the owner (decisions.md, architect-review findings, item 14). **It has no task list yet.** The file is not missing, as `team-lead-stage-k.md` says; it says "Tasks not yet written". The lead writes the task list first.
- Acceptance IDs: **0 in the phase file**. IDs in use: T-K-01 and T-K-02 (K-1, on main, `api/tests/db/test_stage_k_project_admin.py`), T-K-03 (K-2, web, not on main). K-3, K-4 and K-5 have no IDs.
- On origin/main: K-1 (`6c70f71`), project admin routes including POST targets, POST stacks, aws-accounts, repositories and members (`api/app/routers/project_admin_api.py`); GAP-1 target and stack creation (`api/tests/db/test_target_stack_admin.py`); GAP-2 forms (`acd1a16`, `web/components/TargetForms.tsx`, `ProjectForms.tsx`); GAP-3 to GAP-6 and their migrations `0004e` to `0004i`. The GAP migrations the K-3 backend needs are on main.
- Not on main: K-2 (`stage-k/k2-onboarding-wizard` `edde27b`, 6 files, 557 lines: `web/app/onboarding/page.tsx`, `web/components/OnboardingSteps.tsx` and test, `ProjectForms.tsx`, `web/lib/onboarding.ts` and test). Remaining scope for K-3 and K-4 is not defined; GAP-1 and GAP-2 already cover part of it. "Verify connections" has no endpoint. Nothing for K-5.
- Stale records: TEAMS.md says K-1 needs review and merge (it is already on main). The team-lead-stage-k definition says the pending items have no endpoint (target and stack endpoints now exist).

## 2. Owned files

The lead may change only:
- `api/app/routers/project_admin_api.py`, `api/app/routers/projects_api.py`
- `api/app/services/stack_admin.py`
- Tests: `api/tests/db/test_stage_k_project_admin.py`, `api/tests/db/test_target_stack_admin.py`, new `api/tests/db/test_stage_k_*.py` (K-3 and K-5)
- `docs/planning/02k-stage-k-onboarding.md` (the task list)

Not owned (do not edit):
- **Developer-07 fix** (`web/app/**`, `web/components/**`): K-2 pages and components, and K-4 forms (`TargetForms.tsx`, `ProjectForms.tsx`, `ManageForms.tsx`). The K web work is blocked until developer-07 merges.
- **Developer-08 fix** (`web/lib/**`, `web/e2e/**`): `web/lib/onboarding.ts` (K-2) is here. Blocked until developer-08 merges. `web/lib/api/client.ts` is shared and goes through the coordinator.
- **Developer-11 fix and coordinator** (`api/app/db/schema.py`, `api/migrations/**`). K-3 and K-5 need no migration. Any change goes to the coordinator first.
- **Developer-09 fix** (`api/app/services/request_queue.py`, `api/app/store/**`) and **developer-10 fix** (inventory). Not used by K.
- Coordinator only: `api/app/mcp_server.py`, `api/app/main.py`, `api/app/config.py`, `api/app/auth/**` (owner review before any change to roles).
- Stage E and F files: none. K does not touch agent, MCP or validator code.

How the lead avoids them: before each commit, run `git diff --name-only origin/main...HEAD` and check every path against this list. K-3 must not duplicate the GAP-1 endpoints already in `project_admin_api.py` (around lines 515 and 586); it extends them.

## 3. First three tasks (in order)

1. **Write the K task list (docs only).** In `docs/planning/02k-stage-k-onboarding.md`: task IDs for K-1 to K-5 with their sub-tasks, owned files, acceptance IDs (keep T-K-01 to T-K-03, add the next free numbers), and the estimate for the Project Manager (decisions.md item 15). Per CLAUDE.md, update the planning file, then `status.md` through the coordinator, then wait for owner review before any code step. Proof: the owner accepts the list.
2. **K-1 closure on main (T-K-01, T-K-02).** Run `api/tests/db/test_stage_k_project_admin.py` on PostgreSQL 16 through the Compose `tests` service. Record the result in the task list and correct the TEAMS status. No code change unless a test fails. Proof: all eight `test_stage_k_01` and `_02` tests pass (three `_01`, five `_02`).
3. **K-5 security tests for existing routes (IDs from task 1).** New `api/tests/db/test_stage_k_security.py`: cross-project writes refused as 404 and audited (on target and stack routes), non-admin refused, no account ID or ARN in stored reference fields (GAP-3), no secret-looking value in a response. Tests use fixtures and stubs only. No AWS or GitHub call. Proof: the new tests pass on PostgreSQL 16.

## 4. Gates (owner or coordinator decisions)

- **K-OWN (owner to confirm):** K-3, K-4 and K-5 have no owner today. **Proposed: the Stage K lead is steward of all three**, with the coordinator as back-up. The lead writes their scope in task 1.
- **K-NAV (owner, team-lead-stage-k rule):** no navigation entry for onboarding without owner approval. Blocks any web change that adds one.
- **K-UI (owner):** keep the existing UI design unless the owner approves a change. Blocks any web redesign in K-2 and K-4.
- **K-VER (owner):** is "verify connections" in Stage K? If yes, it may not call AWS or GitHub before the Stage I gate (decisions.md, architect-review item 14: nothing in K enables real AWS or GitHub writes). Blocks K-3 if it adds a verify route.
- **K-EST (Project Manager, decisions.md item 15):** the lead's estimate sets the Stage K date. Not an owner decision, but blocks the date.
- **K-2 merge (coordinator):** K-2 can merge only after developer-07 and developer-08 land, and after its review.

## 5. Start conditions

- The owner says go, and the coordinator creates `int/stage-k` from origin/main (at least `87a29b8`). The GAP migrations `0004e` to `0004i` are on main, so K-3 backend can start.
- Task 1 (task list) needs no owner gate to start. Code tasks (2 and 3) start after the owner accepts the task list.
- No web task starts before developer-07 and developer-08 merge.

## 6. Parallel plan

- Task 1 (docs) and task 2 (K-1 test run) run in parallel with task 3 (K-5 tests), since they touch different files.
- Stage E and Stage F leads run in parallel. There are no shared files.
- K-3 extension of the routes runs in parallel with E and F. K-4 and K-2 web work runs only after developer-07 and developer-08 merge.

## 7. Reporting

- Report to the Senior Tech Lead (coordinator) in at most 10 lines per batch: task IDs done, tests run, blockers.
- Merge only into `int/stage-k`, with `--no-ff`. Never merge into `main` or `int/project`, never push, never delete branches.
- Named seats (`senior-developer-stage-k-01` to `05`, `developer-stage-k-01`) are planned, not registered (TEAMS section 7). Use only registered agent types, and report the gap to the coordinator.
