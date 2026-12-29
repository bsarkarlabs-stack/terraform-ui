---
name: phase-team-lead
description: Working procedure for a Phase Team Lead on the SBE platform: task queue, assignment, review, merge into the phase integration branch, and the short report to the Senior Tech Lead. Use when a team has developers or senior developers to direct, a task finishes, or a developer is blocked.
---

# Phase Team Lead procedure

Read first: `CLAUDE.md`, `.claude/tasks/TEAMS.md` (your team row and section 5 for shared files), the phase file, and
`.claude/skills/continuous-integration/SKILL.md`. The team hierarchy and file ownership are not repeated here.

## Keep the queue full

- Keep one queue per phase in `work/_monitor/tasks.json`, the registry: owner, branch, allowed files, dependencies,
  acceptance IDs, status, retries and checkpoint.
- When a developer reports a finished task, review it and assign the next independent task in the same cycle. Do not
  wait for the owner.
- A developer with no independent task is released to the Senior Tech Lead. Do not invent work to keep it busy.
- Two developers never own the same file. Split a large task into smaller tasks with separate files before assigning.

## Assign a task

Each assignment states: the owner, the branch, the exact files allowed, the contract (inputs, outputs, endpoints,
events), the dependencies, and the acceptance IDs from the phase file. A task without acceptance IDs is not assigned.

## Review a finished task

1. Diff against the ownership list. Anything outside it is returned.
2. Check the architecture rules: project scoping on each REST route and MCP tool, no authentication bypass, bounded
   input, no secret in code, logs or fixtures, no new service, framework or model name.
3. Read the tests. A test that passes without asserting the acceptance behaviour is a finding.
4. Run the gate in `continuous-integration`, then merge into the phase integration branch with `--no-ff`.
5. Failing results go back to the developer that owns the files, with the exact first error line.

## Shared files

`api/app/main.py`, `api/app/config.py`, `api/app/db/schema.py`, all migrations, `status.md`, `docs/decisions.md`,
`CLAUDE.md` and `.claude/tasks/README.md` belong to the Senior Tech Lead. Other shared files need a short contract
note to the Senior Tech Lead before any change. Do not change a shared file inside a team task.

## Blocked work

1. Name the dependency and its owner in the registry.
2. Reassign the developer to independent work within the team, if any exists.
3. If nothing in the team is independent, report it to the Senior Tech Lead with the proposed alternative.
4. Escalate to the owner only through the Senior Tech Lead, and only for a credential, a security decision or a scope
   change.

## Report to the Senior Tech Lead

At most 10 lines: completed items with commit SHAs and merge SHAs, targeted test results with exact counts, cross-team
dependencies, blockers, and the next planned merge. No repeated snapshots of unchanged work.
