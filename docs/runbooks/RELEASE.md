# Platform publication

Platform repository: `main` only. No feature, agent or temporary branches and no worktrees; only Aarav commits (D-016).

1. Candidate is a clean commit: no `.env`, kit prompts, work folders or secrets. Scan the diff before committing.
2. QA (Meera) and Second Owner (Naina) verdicts recorded for that exact SHA.
3. Verify `origin` is bsarkarlabs-stack/terraform-ui; resolve the default branch from the remote (`git ls-remote --symref`).
4. Check `.github/` and repository settings visible to us for push triggers that could deploy. Stop if one would.
5. `git fetch`; require fast-forward. Never force.
6. Push, verify remote SHA, clone into a fresh directory, rerun the full local suite there.
7. No access: push to a temporary local bare repository instead and report the remote push as pending.
