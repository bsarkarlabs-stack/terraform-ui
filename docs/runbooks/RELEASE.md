# Integration and promotion

```
parallel-development (Laptop 2) --> dev (Laptop 1) --> staging --> uat --> main
          ^                          |
          +---- integrated code -----+
```

| Branch | Purpose | Who writes |
|---|---|---|
| `parallel-development` | Laptop 2 development | Laptop 2. Laptop 1 only returns integrated code |
| `dev` | Laptop 1 development and integration of both laptops | Laptop 1 |
| `staging` | Integrated milestone under full regression | Laptop 1, promotion only |
| `uat` | Candidate for final acceptance | Laptop 1, promotion only |
| `main` | Production branch: accepted releases only | Laptop 1, promotion only |

- Nobody develops on `staging`, `uat` or `main`. A defect found there is fixed on `dev` and promoted again.
- Promotion is a fast-forward of the same commit, so its evidence stays valid and unchanged tests are not repeated.
- No force push, history rewrite, other branches or worktrees. On Laptop 1 only Aarav commits.
- These are Git branches, not deployed environments. No step deploys or runs a real apply. Each check runs in local Docker.

## Before every push, to any branch

1. Clean commit: no `.env`, work folders, private notes or secrets. Scan the diff.
2. `origin` is `bsarkarlabs-stack/terraform-ui`.
3. Branch rules, webhooks and connected apps have been looked at, including rules that match the names `staging`, `uat` or
   `main`. Stop if a push would start a deployment (D-033).
4. `git fetch`, then a fast-forward push only. Compare the remote SHA afterwards.

## Integrate Laptop 2 work into `dev` (after the user says it is pushed)

1. `git fetch origin`. Compare `origin/parallel-development` with the SHA in the handover file.
2. Review `git log` and `git diff dev...origin/parallel-development`. Reject changes to restricted files, secrets, weakened
   tests or missing local Docker evidence.
3. Commit local work first, then `git merge --no-ff origin/parallel-development` on `dev`.
4. Fix the migration order (one head) and check that unfinished features are behind a flag that is off.
5. Run the affected tests of both sides and the workflow tests. Laptop 1 developers fix defects.
6. Return the result with `git push origin dev:parallel-development`. If refused, fetch and merge again. Record the SHA in
   `docs/TASK_REGISTER.md`.

## Promotion gates

| Step | Required on the exact commit | Decided by |
|---|---|---|
| `dev` -> `staging` | A milestone is complete. Every included task is VERIFIED (D-037: independent QA PASS on an identifiable revision), or its feature flag is off. One migration head; upgrade from an empty database and from the previous milestone works. Full API suite and full desktop suite (admin, requester, auditor) pass with unfinished features off. Task VERIFIED is not this gate | Aarav, after Meera's role |
| `staging` -> `uat` | Workflow integration tests pass, with each accepted feature's flag on and also off. Security pack passes. No open high or critical defect. Alignment review done | Aarav, after Naina |
| `uat` -> `main` | All approved phases accepted. Comprehensive security test, complete product E2E, and performance, load and resource tests pass. Only accepted features are on. Release evidence complete (T-Z01, T-Z02) | Aarav, after Meera's role and Naina on that SHA |

After `main`: clone into a fresh folder and run the full local suite there (T-Z04). Real services and real sign-offs stay
listed as pending; they are never replaced by a simulated result.

```powershell
# Always name source and target. Run only the line whose gate has passed.
git fetch origin
git push origin refs/remotes/origin/dev:refs/heads/staging
git push origin refs/remotes/origin/staging:refs/heads/uat
git push origin refs/remotes/origin/uat:refs/heads/main
```

The first push creates `staging` and `uat`; later ones must fast-forward. Local `main` on Laptop 1 holds work-in-progress
commits from before D-036: never push it, and never commit to it.

Without access to the remote, rehearse on a temporary local bare repository and report the push as pending.

## Feature flags

`api/app/feature_flags.py` lists them. All are off by default. Laptop 1 sets `accepted=True` after independent QA; without
it the API refuses to start with the flag on outside local or test. Test a flagged feature on and off. A flag never turns
off existing protection. Delete the flag once the feature is released.
