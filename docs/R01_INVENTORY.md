# R01 inventory (Laptop 1 platform checkout)

Recorded 2026-12-31 by the PM from git facts only. Reviewer: Naina (read-only). No product files changed.

- Branch: `dev`
- HEAD: `40d1297c15f0f1d960397bd64f4e0bda34f7390b` (fix(I02-B): commit lease-token refusal, clone ownership guard and two-process DB proofs)
- origin/dev: `3b500855e7bec7251a9aaf671dcbaea7ed2639d9`; local dev is 9 commits ahead and 0 behind (after `git fetch origin`).
- Remotes: `origin` = `https://github.com/bsarkarlabs-stack/terraform-ui.git` (fetch and push).
- core.autocrlf: `true` (working copy has CRLF; repo blobs are LF-normalised, so git warnings about CRLF are expected).
- Tags: none. Stash: none. Staged: 0 files.

## Local branches

```
dev 40d1297 fix(I02-B): commit lease-token refusal, clone ownership guard and two-process DB proofs
main 89c2552 docs: record 14:40 QA result and held push
parallel-development ea595a7 docs(K02): record the pushed stack-dependency commit SHA
staging 9d6be53 feat: GitHub and Bitbucket source adapters, tested on local repositories (N04)
uat 9d6be53 feat: GitHub and Bitbucket source adapters, tested on local repositories (N04)
wip/cf-handover-20261230 828cebd WIP: C-F handover snapshot, NOT accepted, NOT verified
```

## Worktrees

```
D:/github-bhupendralabs-slack/terraform-ui    40d1297 [dev]
D:/github-bhupendralabs-slack/terraform-ui-l2 ea595a7 [parallel-development]
```
The Laptop 2 worktree (`terraform-ui-l2`, `parallel-development` at `ea595a7`) is paused and was not touched.

## Working tree at HEAD

- Modified tracked files: 31
- Untracked files: 17

### Modified (tracked)
```
api/app/domain/secret_check.py
api/app/guardrails.py
api/app/main.py
api/app/ops/managed_db.py
api/app/routers/projects_api.py
api/app/routers/secrets_api.py
api/app/secrets/write_only.py
api/app/security/redaction.py
api/app/services/audit.py
api/app/services/requests_db.py
api/tests/db/test_auth_rbac.py
api/tests/db/test_queue_race_fixes_db.py
api/tests/db/test_recovery.py
api/tests/db/test_sweep_and_live.py
api/tests/db/test_two_process_claim.py
api/tests/e2e/client.py
api/tests/unit/test_e2e_marker_paths.py
api/tests/unit/test_f04_no_platform_hcl_fix_queue.py
api/tests/unit/test_stage_i_database.py
api/tests/unit/test_stage_i_guardrail.py
api/tests/unit/test_stage_i_hardening.py
api/tests/unit/test_stage_j_secrets_audit.py
api/tests/unit/test_stage_k_01_onboarding_drafts.py
api/tests/unit/test_stage_k_03_connections.py
docs/decisions.md
web/app/api/events/route.ts
web/app/onboarding/actions.test.ts
web/app/onboarding/actions.ts
web/app/onboarding/page.tsx
web/e2e/acceptance/t-c02-connected-dashboard.spec.ts
web/lib/live-events.test.ts
```
### Untracked
```
api/app/auth/oidc_fake.py
api/app/routers/identity_fake_api.py
api/tests/db/test_b03_origin_idempotency.py
api/tests/db/test_failed_claim_lease_release.py
api/tests/unit/test_b02_default_deny.py
api/tests/unit/test_b06_event_intervals.py
api/tests/unit/test_stage_i03_reference_route.py
api/tests/unit/test_stage_i03_zoya_fixes.py
api/tests/unit/test_stage_j_02_fake_oidc.py
api/tests/unit/test_stage_k02_stack_list_route.py
api/tests/unit/test_sweep_loop.py
docs/R01_INVENTORY.md
web/components/onboarding-draft-editor.test.tsx
web/components/onboarding-draft-editor.tsx
web/lib/onboarding-draft-state.test.ts
web/lib/onboarding-draft-state.ts
web/tc3-timing.mjs
```

Owner of each path is recorded in `docs/TASK_REGISTER.md` (writer column). Paths with no owner are listed in the R02 review (Kavya).
