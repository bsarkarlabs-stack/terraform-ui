---
name: continuous-integration
description: Branch model, merge gates and preview rules for continuous integration on the SBE platform. Use when merging an approved developer commit into a phase integration branch, integrating phase branches into the project integration branch, resolving a conflict, or rebuilding the local preview.
---

# Continuous integration

Scope: how approved work moves from a developer branch to `main`. The architecture, the team hierarchy and the
migration chain are in `.claude/tasks/TEAMS.md`. This skill does not repeat them.

## Branch model

| Level | Branch | Who merges into it | Who may merge from it |
|---|---|---|---|
| 1 | Developer feature branch (`agent/dev-0N/<topic>`, `agent/senior-*/<topic>`) | The developer commits only | Nobody |
| 2 | Phase integration branch (`int/<phase>`, one per team) | Phase Team Lead | Senior Tech Lead |
| 3 | Project integration branch (`int/project`, the release candidate) | Senior Tech Lead | Senior Tech Lead only |
| 4 | `main` | Senior Tech Lead, after owner authorisation | Nobody else |

- Existing branches keep their names. A branch is moved into the model above only when it is integrated.
- Only the Senior Tech Lead pushes, and only after the owner authorises that push.

## Gate for a level 1 to level 2 merge (Phase Team Lead)

1. The developer's report gives the commit SHA, the files changed and the test commands with their exact results.
2. Every changed file is in the task's ownership list. Anything outside it goes back to the Senior Tech Lead first.
3. Run the targeted tests the task names. Also run the quality gates for the touched files:
   API: `ruff check`, `ruff format --check`, `mypy`. Web: `npm run lint`, `npx tsc --noEmit`, `npm test`.
4. Secret scan on the diff (`git grep` of the staged or committed range). No `.env`, state, plan or real `tfvars`.
5. If the commit adds a migration: `alembic heads` returns exactly one head after the merge.
6. Merge with `git merge --no-ff`, a merge message file in the scratchpad, and the trailer
   `Co-Authored-By: Claude Haiku 5.5 <noreply@anthropic.com>`. Report the merge SHA to the Senior Tech Lead.

## Gate for a level 2 to level 3 merge (Senior Tech Lead)

1. Merge phase branches in the dependency order in `TEAMS.md` section 7. One branch at a time.
2. After each merge, run the targeted tests of that phase plus the lint and type-check of the touched code.
3. The full PostgreSQL API suite and the browser suites run once per release candidate, not after each merge.
4. Conflicts are resolved in the integration worktree. Never patch a developer's branch silently. If the resolution
   changes behaviour, the author of that branch confirms it before the merge is kept.
5. Preview: after a merge that changes the running product, rebuild the local preview once, only when no test stack
   holds ports 3000, 8000, 13000 or 18000. A failed build means the merge is not reported as previewable.

## Unfinished or incompatible work

- Keep it on its branch and out of the integration branch. Merge it only when its gate passes.
- If a finished part must land before the rest, merge that part alone. Put the unfinished part behind a boundary
  that already exists in the code: a route that is not mounted, a setting that defaults to off, or a Compose profile.
- Do not add a new feature-flag framework. Do not enable a real Cursor, AWS, GitHub or Terraform action by default.

## Never

- Merge into `main`, push, or rebase a shared branch.
- Use `git stash`, `git push --force` or `git worktree prune` without a dry run and the Senior Tech Lead's review.
- Mark a stage accepted on the strength of a merge. Acceptance is the QA verdict and the owner's decision.
