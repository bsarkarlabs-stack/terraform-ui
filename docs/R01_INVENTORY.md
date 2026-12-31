# R01 inventory (Laptop 1 platform checkout)

Recorded 2026-12-31T10:38:45Z by the PM from git facts only (`git fetch origin dev` run first). Reviewer: Naina (read-only), re-review pending on this revision. No product files changed by this inventory.

## Repository facts

- Branch: `dev`
- HEAD: `dfbd0f1da4aeb8628b5e0c769dca76356ba10a87` (`dfbd0f1`, docs: record B01 QA PASS on 2aafd15 (VERIFIED withheld))
- origin/dev (after fetch): `3b500855e7bec7251a9aaf671dcbaea7ed2639d9`
- Local dev vs origin/dev: 11 commit(s) ahead, 0 behind.
- Commits ahead of origin/dev (oldest last):
```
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
- Remote: `origin	https://github.com/bsarkarlabs-stack/terraform-ui.git (fetch)` (fetch and push).
- Remote identity check: the remote URL is the approved owner repo (`bsarkarlabs-stack/terraform-ui`), as recorded in OWNER_AUTHORITY.md.
- Ancestry checks: `3a7e01f` is an ancestor of HEAD: yes. `eef5a5b` is an ancestor of origin/dev: yes. (The register's `eef5a5b` reference is an older origin/dev commit, not a second tip.)
- core.autocrlf: `true` (working copy CRLF, repo blobs LF).
- Tags: 0. Stash entries: 0. Staged files: 0.

## Local branches (name, short SHA, upstream, subject)

```
dev dfbd0f1 origin/dev docs: record B01 QA PASS on 2aafd15 (VERIFIED withheld)
main 89c2552 origin/main docs: record 14:40 QA result and held push
parallel-development ea595a7  docs(K02): record the pushed stack-dependency commit SHA
staging 9d6be53  feat: GitHub and Bitbucket source adapters, tested on local repositories (N04)
uat 9d6be53  feat: GitHub and Bitbucket source adapters, tested on local repositories (N04)
wip/cf-handover-20261230 828cebd  WIP: C-F handover snapshot, NOT accepted, NOT verified
```

## Worktrees

```
D:/github-bhupendralabs-slack/terraform-ui    dfbd0f1 [dev]
D:/github-bhupendralabs-slack/terraform-ui-l2 ea595a7 [parallel-development]
```
The Laptop 2 worktree (`terraform-ui-l2`, `parallel-development` at `ea595a7`) is paused. It was not modified by this inventory.

## Working tree at HEAD

- Modified tracked files: 55
- Untracked files: 21

### Modified (tracked)
```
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
docs/TASK_REGISTER.md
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

Owners of each path are recorded in `docs/TASK_REGISTER.md` (writer column). Ownership and review of these uncommitted paths belong to R02 and are not decided here.
