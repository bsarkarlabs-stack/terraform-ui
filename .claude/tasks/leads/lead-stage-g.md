# Lead brief: Stage G (plan, approval, apply, import)

Base: origin/main `87a29b8`, 29 Dec 2026. Team: `team-lead-stage-g` (Phase Team Lead). Full-stack lead: one senior-developer-stage-g seat, assigned by the coordinator (no definition file exists yet, see TEAMS.md section 7). Integration branch: `int/stage-g` (not yet created).

**Status: DESIGN ONLY.** No code and no AWS work until the owner decides P-1 to P-22 (`team-lead-stage-g.md`).

## 1. Scope

- Sources: `docs/design/stage-g-plan.md` (on main, DRAFT) and `.claude/tasks/06-approval-apply.md` (file is labelled Phase M5; its G-IMP-1 to G-IMP-4 and SEC-G1 to SEC-G3 items are Stage G).
- **No Stage G phase file exists.** Task G0-3 in the plan asks the leader to write one. Until then the IDs below come from plan section 7.
- **Acceptance IDs: 41.** T5-01 to T5-12 (12); T-G-IMP-01, 02 (2); T-G1-01 to 03 (3); T-G2-01 to 04 (4); T-G3-01 to 04 (4); T-G4-01 to 03 (3); T-G5-01, 02 (2); T-G6-01, 02 (2); T-G8-01, T-G9-01, T-G10-01, T-G11-01 (4); T-SEC-G1 to G3 (3); S-03, S-04 (2).
- **On main:** `docs/design/stage-g-plan.md` (`18920d1`), the Stage G items in `06-approval-apply.md`, `team-lead-stage-g.md`, `.claude/tasks/RULES.md` rules, the `.terraform.lock.hcl` rule (`81a2e9b`).
- **Not on main:** owner decisions P-1 to P-12 on `docs/stage-g-owner-decisions-p1-p12` (`7a9d909`, not an ancestor of origin/main). `docs/decisions.md` has no Stage G entry.
- **On no branch:** any Stage G code, migration, workflow or UI. There is no `.github/` directory on main.

## 2. Owned files

New paths only (none exist yet):
- `api/app/domain/plan_classifier.py`, `api/app/domain/approval_policy.py`
- `api/app/services/approvals.py`, `api/app/services/apply_gate.py`, `api/app/services/plan_ingest.py`
- `api/app/routers/approvals_api.py`, `api/app/routers/plans_api.py`
- `api/tests/unit/test_stage_g_*.py`, `api/tests/db/test_stage_g_*.py`, `tests/fixtures/stage_g/`
- `docs/design/stage-g-*.md` (the plan itself changes only by owner-reviewed revision)

Not owned (do not touch):
- Project Manager only: `api/app/main.py` (router registration needs a contract note), `api/app/config.py`, `api/app/db/schema.py`, every file in `api/migrations/versions/`. The Stage G migration (`0007`, P-13) is written only after the PM agrees.
- Fix branches: `request_queue.py` and `api/app/store/` (dev-09); `api/app/services/inventory.py`, `api/app/db/inventory.py`, `api/app/routers/inventory_api.py` (dev-10); `api/app/db/schema.py` and migrations (dev-11); `web/app/**` and `web/components/**`, including `web/app/requests/[id]/plan/page.tsx` (dev-07); `web/lib/**` and `web/e2e/**` (dev-08). Stage G web work (G4) waits for dev-07 and dev-08 to merge.
- The automation repository is outside this repo. Its name is open (P-2). No workflow file is written here: RULES.md allows workflow changes only through owner-reviewed commits.
- No `terraform apply`, no state or plan files, no AWS, GitHub or Cursor call.

Note on the fix branches: `agent/dev-05/*` to `agent/dev-11/*` are all ancestors of origin/main (nothing unmerged). The coordinator should confirm whether those fixes are still active in worktrees.

## 3. First three tasks, in order

1. **G0-1 and G0-2: decisions and pipeline document.** Write `docs/design/stage-g-pipeline.md` (new). Draft the decision entries for P-1 to P-22 and give them to the leader. The lead does not edit `docs/decisions.md`. Proof: a host-only traceability check that all 41 IDs in plan section 7 appear in the Stage G phase file (script to be proposed to the coordinator).
2. **G1-1 to G1-3: classifier and policy.** Pure functions over a fixed plan-JSON fixture. Proof: T-G1-01 (unknown plan refused), T-G1-02 (counts match fixture), T-G1-03 (stack not listed needs approval). Host-only, from the worktree's `api` venv. G1-1 file location waits for P-2 and P-5.
3. **G2-1 to G2-4: approval model and endpoints.** Proof: T-G2-01 (stored decision cannot be updated or deleted), T-G2-02 (hash A cannot approve hash B), T-G2-03 (expiry), T-G2-04 (reject), plus T5-03 and T5-04. PostgreSQL 16 in the lead's own Compose project, never the `sbe-e2e` project. Blocked until P-3, P-4, P-13 are decided and the migration is agreed with the PM and dev-11.

## 4. Gates

**Blocks Stage G (real work):**
- **Owner decisions P-1 to P-22.** Status of the 22 items:
  - DECIDED on the docs branch, but not confirmed by the owner and not in decisions.md: P-1, P-5, P-6, P-7, P-9, P-10, P-12. Treat them as proposals. CLAUDE.md says not to lock a decision the owner has not made.
  - PENDING with a reason on the docs branch: P-2 (repo name is an owner fact), P-3 (governance), P-4 (policy hours), P-8 (retention), P-11 (verification scope).
  - PENDING, with only the plan's note and no "why not decided" line on the docs branch: P-13 to P-22. P-13, P-14 and P-15 affect the first code. P-19 (owner sign-off to make the first AWS change) blocks G14 and all real AWS calls.
- **Stage E and F acceptance** (plan section 3.4). Not met: E.11 real Cursor test is pending; F is not wired.
- **Stage D acceptance.** Not met: S-8 is pending (TEAMS.md section 10).
- **M4 exit check** (`05-pr-plan.md`). No record in `status.md`; that file is blocked on the M3 exit and on I-4.
- **Security review before M5** (RULES.md). Not done.
- **Stage I gate.** `stage-i-plan.md` section 1 says Stage I blocks G and H. The G plan section 3.4 does not list it. The owner must resolve this.

**Steward role.** The lead keeps the Stage G open-decision register current (ID, status, reason, what it blocks) and sends each change to the coordinator. The lead does not change a decision's status. This is not the `steward` skill, which watches a pull request and is never invoked by an agent.

## 5. Start conditions

- Now: design documents, fixture work, and the classifier design. None of these calls AWS.
- Code from G1 onward: the owner has decided P-1 to P-22, the Stage G phase file exists with its IDs, and the migration number is agreed.
- Any plan job, GitHub call or AWS call: P-2, P-15 and P-19 decided, and the gates in section 4 cleared.

## 6. Parallel plan

- **Stage H:** reads the plan-JSON contract only after G1-2 is merged in `int/stage-g`. Until then H uses its own fixtures.
- **Stage I:** SI-9.3 (lock-file check) and G3-3 (lock gate in the plan job) meet at the lock-file rule. Stage G owns the plan-side check. Stage I owns the release check. Agree the interface first.
- **Stage J:** no shared files. Both need S-04 (tenant isolation): J owns `api/app/auth/`, G owns approvals.
- **Testing lead:** runs T5 and T-G tests only when the owner says so.

## 7. Reporting

- Report to the Senior Tech Lead (coordinator) in at most 10 lines: branch, SHA, tests run with exact results, open gates.
- Merge only into `int/stage-g`, with `--no-ff` and the `continuous-integration` gate. Never into `int/project` or `main`. Never push.
- Commit locally with the trailer `Co-Authored-By: Claude Haiku 5.5 <noreply@anthropic.com>`.
