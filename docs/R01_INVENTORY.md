# R01 inventory (Laptop 1 platform checkout)

Recorded 2026-12-31T10:42:49Z by the PM from git facts only, after `git fetch origin dev`. Review history: first FAIL (stale HEAD and tree counts); second FAIL on e8f8332 (stale HEAD and ahead count, ownership claim, missing sections); third FAIL on cd52ea1 (a path-prefix parse error that dropped `api/app/domain/secret_check.py` from the Modified list, and a missing register reference). This revision fixes those. Independent re-review by Naina is pending on the commit that adds this file.

## Revision note

This file is committed in the commit after `0c4c99e`. Every fact below is the state at the recording time above, not after the commit. Earlier recording times (10:38:20Z and 10:38:45Z in earlier revisions) are superseded by 2026-12-31T10:42:49Z; they came from earlier generation runs and a hand-typed line. The commit that adds this file is recorded in the R01 register row.

## Repository facts

- Branch: `dev`
- HEAD at recording: `0c4c99e80a13a0f5021938ebb3419e191135d8b2` (`0c4c99e 2026-12-31 16:11:51 +0530 docs: mark the two historical origin/dev lines in LEDGER_CF as historical`)
- Base commit before this inventory series: `dfbd0f1` (`dfbd0f1 2026-12-31 15:54:39 +0530 docs: record B01 QA PASS on 2aafd15 (VERIFIED withheld)`)
- origin/dev (after fetch): `3b500855e7bec7251a9aaf671dcbaea7ed2639d9`
- Local dev vs origin/dev: 14 commit(s) ahead, 0 behind. Ahead list (oldest last):
```
0c4c99e docs: mark the two historical origin/dev lines in LEDGER_CF as historical
cd52ea1 docs: R01 inventory revision 3 with revision note, ancestry exits, sections and historical origin lines
e8f8332 docs: rewrite R01 inventory from fresh git facts; withdraw unsupported VERIFIED claims
dfbd0f1 docs: record B01 QA PASS on 2aafd15 (VERIFIED withheld)
b0d2dc9 docs: R01 inventory of the Laptop 1 checkout (pending Naina QA)
40d1297 fix(I02-B): commit lease-token refusal, clone ownership guard and two-process DB proofs
63e9e61 test(K04): add PostgreSQL tenant-isolation test and close unit test gaps
2aafd15 fix(F04,I02-B): ask the store before removing a clone; release the lease before discard on failed claim
12b2bf4 docs: record I02-B container QA PASS (Aman) with VERIFIED withheld
bd12318 docs: add Laptop 1 rows R01-R06, A01-A03, B01-B07, I01, I02 to task register
d309016 fix(K04): remove duplicated project_activation_api import and include in main.py
5a34e95 feat(K04): project activation service, API route and web activation page
823adde chore(compose): non-root tests service, internal data network, mask root .env
2f907ca fix(K02): import stack_dependencies from app.db.extensions in concurrency test
```
- origin/main: `9d6be53`. Local main: `89c2552`. Divergence (behind, ahead): `0 3`.
- Remote: `origin	https://github.com/bsarkarlabs-stack/terraform-ui.git (fetch)` (fetch and push). Remote identity: `bsarkarlabs-stack/terraform-ui`, as named in OWNER_AUTHORITY.md.
- Ancestry checks, run at recording:
  - `git merge-base --is-ancestor 3a7e01f HEAD` exit 0. Yes: 3a7e01f is an ancestor of HEAD.
  - `git merge-base --is-ancestor eef5a5b origin/dev` exit 0. Yes: eef5a5b is an ancestor of origin/dev. The older "current origin/dev is eef5a5b" lines in the register and ledger are historical.
- core.autocrlf: `true`. Working copy CRLF, repo blobs LF.
- Tags: 0. Stash entries: 0. Staged files: 0.

## Local branches (name, short SHA, upstream, subject)

```
dev 0c4c99e origin/dev docs: mark the two historical origin/dev lines in LEDGER_CF as historical
main 89c2552 origin/main docs: record 14:40 QA result and held push
parallel-development ea595a7  docs(K02): record the pushed stack-dependency commit SHA
staging 9d6be53  feat: GitHub and Bitbucket source adapters, tested on local repositories (N04)
uat 9d6be53  feat: GitHub and Bitbucket source adapters, tested on local repositories (N04)
wip/cf-handover-20261230 828cebd  WIP: C-F handover snapshot, NOT accepted, NOT verified
```

## Worktrees

```
D:/github-bhupendralabs-slack/terraform-ui    0c4c99e [dev]
D:/github-bhupendralabs-slack/terraform-ui-l2 ea595a7 [parallel-development]
```

Laptop 2 worktree (`terraform-ui-l2`, `parallel-development`), read at recording: HEAD `ea595a7`, 0 modified and 0 untracked. This is a status read only. It does not show that Laptop 2 is paused or unchanged by anyone else; that is recorded as a claim in the register.

## Working tree at recording

- Modified tracked files: 55
- Untracked files: 21
- Counts cross-checked against `git status --porcelain` line count (76 lines = modified + untracked).
- Ownership: TASK_REGISTER.md has no per-path owner table. Its writer column is per task, and it does not list most of these paths. No path below is assigned to an owner by this inventory. Owner assignment is R02, not done here.

### Modified (tracked)
```
api/app/domain/secret_check.py
api/app/guardrails.py
api/app/main.py
api/app/ops/managed_db.py
api/app/routers/project_admin_api.py
api/app/routers/projects_api.py
api/app/routers/secrets_api.py
api/app/secrets/write_only.py
api/app/security/redaction.py
api/app/services/audit.py
api/app/services/requests_db.py
api/app/services/stack_conflict.py
api/migrations/env.py
api/tests/db/test_auth_rbac.py
api/tests/db/test_migration_roundtrip.py
api/tests/db/test_queue_race_fixes_db.py
api/tests/db/test_recovery.py
api/tests/db/test_schema_constraints.py
api/tests/db/test_sweep_and_live.py
api/tests/db/test_two_process_claim.py
api/tests/e2e/client.py
api/tests/unit/test_e2e_marker_paths.py
api/tests/unit/test_f04_no_platform_hcl_fix_queue.py
api/tests/unit/test_stage_f_conflict_and_validator.py
api/tests/unit/test_stage_i_database.py
api/tests/unit/test_stage_i_guardrail.py
api/tests/unit/test_stage_i_hardening.py
api/tests/unit/test_stage_j_secrets_audit.py
api/tests/unit/test_stage_k_01_onboarding_drafts.py
api/tests/unit/test_stage_k_03_connections.py
docs/decisions.md
status.md
web/app/api/events/route.ts
web/app/catalog/page.tsx
web/app/onboarding/actions.test.ts
web/app/onboarding/actions.ts
web/app/onboarding/page.tsx
web/app/page.tsx
web/app/projects/[id]/page.tsx
web/app/requests/[id]/page.test.tsx
web/app/requests/[id]/page.tsx
web/app/requests/new/actions.test.ts
web/app/requests/new/page.tsx
web/app/requests/page.tsx
web/app/requests/request-screens.test.tsx
web/app/settings/page.tsx
web/components/LayoutData.tsx
web/components/Nav.test.tsx
web/components/Nav.tsx
web/e2e/acceptance/t-c02-connected-dashboard.spec.ts
web/lib/change-payload.test.ts
web/lib/change-payload.ts
web/lib/live-events.test.ts
web/lib/request-view.test.ts
web/lib/request-view.ts
```
### Untracked
```
api/app/auth/oidc_fake.py
api/app/routers/identity_fake_api.py
api/tests/db/test_b03_origin_idempotency.py
api/tests/db/test_failed_claim_lease_release.py
api/tests/db/test_stack_conflict_disclosure.py
api/tests/unit/test_b02_default_deny.py
api/tests/unit/test_b06_event_intervals.py
api/tests/unit/test_stage_i03_reference_route.py
api/tests/unit/test_stage_i03_zoya_fixes.py
api/tests/unit/test_stage_j_02_fake_oidc.py
api/tests/unit/test_stage_k02_stack_list_route.py
api/tests/unit/test_sweep_loop.py
docs/R03_PREREQUISITES.md
web/app/catalog/page.test.tsx
web/app/settings/page.test.tsx
web/components/LayoutData.test.tsx
web/components/onboarding-draft-editor.test.tsx
web/components/onboarding-draft-editor.tsx
web/lib/onboarding-draft-state.test.ts
web/lib/onboarding-draft-state.ts
web/tc3-timing.mjs
```

## Could not verify

- Remote-side state on GitHub: the remote tip is the fetched value only. No GitHub-side check was made.
- Git history older than what the reflog keeps: only reflog-based history was read.
- Laptop 2 contents: only the worktree status count above, no file-level review.
- `docs/R01_INVENTORY.md` itself: it is written by this run and is not in the lists above, because it is untracked or modified only after this count. It is committed in a0931c4 (revision 4).

## Not checked

- Contents of any modified or untracked file (R02 and QA lanes own that).
- Whether any uncommitted change is correct or safe to commit.
- Test results of any kind.
- Laptop 2 pause status (only a claim in the register).
