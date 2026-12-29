---
name: git-worktree-workflow
description: Git worktree, branch and commit rules for parallel development on the SBE platform. Use when creating a worktree, committing a task, checking branch state, or preparing a branch for integration.
---

# Git worktree and commit rules

- Work only in your own worktree under `.claude/worktrees/`, on your own branch. Do not work in the main checkout.
- Commit locally only. Never push. Never merge. Phase Team Leads merge approved commits into their phase integration
  branch. Only the Senior Tech Lead merges into the project integration branch and into `main`
  (see `continuous-integration`).
- Never rewrite history: no rebase of shared branches, no amend of a commit that has been shared, no force push.
- Never use a bare `git stash` or `git stash pop`. The stash list is shared with other sessions. If you must set work
  aside, commit it as a WIP commit on your own branch.
- Never force-remove a worktree and never run `git worktree prune` without a dry run and the Tech Lead's review. A
  worktree with uncommitted or unintegrated work is never removed.
- Set the author identity on the command when the environment has none:
  `git -c user.name=<agent> -c user.email=<agent>@agents.invalid commit -F <message-file>`.
- Write the commit message to a file in the scratchpad. Use the imperative mood, and end with
  `Co-Authored-By: Claude Haiku 5.5 <noreply@anthropic.com>`.
- Before you commit, check that every staged file is in your task's ownership list. If it is not, stop and report it.
- Do not commit `.env`, state files, plans, real `tfvars`, local output or the `work/` monitor folder.
