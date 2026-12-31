# Defect queue (QA-reported bugs)

Owner: dedicated bug-fix developer. Branch: `dev`. Only QA marks a fix CLOSED after an independent retest.

Status values: OPEN, FIXED-AWAITING-RETEST, CLOSED, REOPENED.

Host checks only (no Docker, no Playwright). QA retests in containers.

| ID | Found by | Symptom | Root cause | Fix commit | Retest by | Status |
|---|---|---|---|---|---|---|
| DEF-001 (CRITICAL) | Ritu | Web chunk scripts miss the CSP nonce, so React does not boot. | Prerendered static shell builds async chunk tags without a request nonce. Fixed by Omkar in layout and CSP (web/app/layout.tsx, web/lib/csp.ts), not by the bug-fix developer. | 45869af (Omkar, I01-B). Not authored here. | Ritu | FIXED-AWAITING-RETEST. Owned by Omkar. Host check: `npx vitest run app/layout.test.tsx` exit 0, 7 passed. Browser retest pending. Files web/proxy.ts, web/lib/csp.ts and web/next.config.ts were not edited here. |
| DEF-002 | QA | K02 mapping view (OnboardingMapping) was not mounted on the environments page. | c9b079f added the view with "Not mounted yet". The page never imported or rendered it. | a2b73e9 | QA | FIXED-AWAITING-RETEST. Host checks: `npx vitest run components/onboarding-mapping` exit 0, 18 passed; `npx eslint app/environments/page.tsx` exit 0; tsc reports no error in app/environments. Mounted for project admins, using the targets, accounts and stacks already loaded. |
| DEF-003 | Dev lead | web/components/SubnetForm.tsx was edited by H01 (c9b079f) outside its listed paths. Check compile and tests. | Out-of-scope 2-line edit (import of pilotReviewRow and one review row). No functional defect found. | none (no code change needed) | QA | FIXED-AWAITING-RETEST. Host checks: `npx vitest run components/SubnetForm.test.tsx components/subnet-pilot/subnet-pilot-plan.test.ts` exit 0, 6 passed; `npx eslint components/SubnetForm.tsx components/subnet-pilot/subnet-pilot-plan.ts` exit 0; tsc reports no error in these files. Other edits were not reverted. |
| DEF-004 | bug-fix developer (host tsc) | `npx tsc --noEmit` exits 2 on uncommitted plan-review files. | In-flight G02/G04 work in the shared worktree (web/lib/plan-review.ts, web/lib/api/plan-review.ts, web/app/requests/[id]/plan, web/app/requests/[id]/runs). Not in this queue's paths. | - | QA | OPEN. Not fixed here. Re-run tsc after the owning developer commits. Errors seen: missing exports getRequestRun, retryRequestRun, canRetryRun, runNote, runStateLabel, RunOut, and run_id on PlanOut in test files. |
