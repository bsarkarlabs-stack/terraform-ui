# Platform publication

Two branches (D-028): `main` for Laptop 1 and `parallel-development` for Laptop 2. No other new branches and no worktrees.
On Laptop 1 only Aarav commits; on Laptop 2 only its Development Lead commits. The steps under "Publish `main`" apply to
`main`. Sharing a work-in-progress baseline on `parallel-development` is not a release.

## Integrate Laptop 2 work (after the user says it is pushed)

1. `git fetch origin`. Compare `origin/parallel-development` with the SHA in the handover file.
2. Review `git log` and `git diff main...origin/parallel-development`. Reject changes to restricted files, secrets or
   weakened tests. Read the QA evidence.
3. Commit or finish local work first, then `git merge --no-ff origin/parallel-development` on local `main`.
4. Fix the migration order (one head) and apply requested shared-file changes.
5. Run affected tests, then full regression for the integration. Laptop 1 developers fix defects.
6. Return the result: `git push origin main:parallel-development`. It must be a fast-forward. If refused, fetch and
   merge again. Never force. Record the SHA in `docs/TASK_REGISTER.md`.
7. `origin/main` moves only through the steps below.

## Publish `main`

1. Candidate is a clean commit: no `.env`, kit prompts, work folders or secrets. Scan the diff before committing.
2. QA (Meera) and Second Owner (Naina) verdicts recorded for that exact SHA.
3. Verify `origin` is bsarkarlabs-stack/terraform-ui; resolve the default branch from the remote (`git ls-remote --symref`).
4. Check `.github/` and repository settings visible to us for push triggers that could deploy. Stop if one would.
5. `git fetch`; require fast-forward. Never force.
6. Push, verify remote SHA, clone into a fresh directory, rerun the full local suite there.
7. No access: push to a temporary local bare repository instead and report the remote push as pending.
