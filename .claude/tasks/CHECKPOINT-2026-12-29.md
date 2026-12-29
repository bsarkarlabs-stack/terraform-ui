# Controlled shutdown checkpoint, 29 Dec 2026

Purpose: record every unfinished task, its owner and its resume point, so the session can restart from saved state. Nothing here is merged or pushed. Every branch named below is preserved as-is.

## Repository state at checkpoint

| Item | Value |
|---|---|
| Integration branch | `int/project` at `557fc13` (19 commits newer than the earlier `47576fc`; `47576fc` is an ancestor) |
| Origin main | `2543d84` (unchanged) |
| Primary checkout | `senior-01/c0-2-field-names` at `b01fa75`, preserved, not touched |
| Restart worktree | `.claude/worktrees/int-project` on `int/project`, clean |
| This record | branch `docs/checkpoint-2026-12-29`, worktree `.claude/worktrees/docs-checkpoint` |

## Agent definitions on int/project

- 22 files in `.claude/agents/`: 21 agents plus the `phase-team-lead.md` template.
- 18 skill folders in `.claude/skills/`, each with `SKILL.md`.
- Validated 29 Dec 2026: names match file names, each has a description, no problems found.

## Unfinished tasks, owners and resume points

Owners are the roles that held the task. Names of agents that are no longer registered are given as roles, because the sessions they ran in have ended.

| Task | Branch and head | Owner (role) | Done | Resume point |
|---|---|---|---|---|
| Stabilization S-5: T-C10 margin and identity runs | `stab/dev-01/s5-margin` `526f5dd` | developer-01 | Margin change, lint, tsc (after `next typegen`) pass | Run the sequence in `docs/stabilization-s5-identity-runs.md` on the E2E stack. Not run. |
| Stage E.20 execution status labels | `stage-e/execution-status-labels` `9c8a7d9` | developer-01 | Full web suite 208/208, lint clean; merges cleanly into `int/project` | Integrate only after the Stage E lead reviews it. Stage E is gated (see Decisions). |
| Stage E migration 0006 and session ORM | `agent/dev-02/e-migration-0006b` `3bdc076` | developer-02 | Enrollment merged; migration reconciled; ORM aligned; `alembic heads` shows one head; ruff and mypy pass | (1) Unit tests in `api/tests/unit/test_agent_sessions_service.py`, not written. (2) Decide whether the session service is kept, since nothing imports it. (3) PostgreSQL run on the single stack. `int/project` has moved since this branch was cut, so re-merge `int/project` first. |
| SSE late-commit fix | `senior-04/sse-late-commit` `7f935de` | senior-04, not registered | Preserved | Edits `web/components/LiveUpdates.tsx`, which is outside the approved scope. Decide: reassign with scope, or close. |
| D.10 consolidation | `senior/d10-consolidate` `269754d` | senior-03, not registered | In progress | QA verdict not recorded. Confirm the verdict, then run PostgreSQL. |
| Stage C acceptance | `int/project` (release candidate) | QA-01 role, reliability role | Matrix saved; no PASS on current head | Five serial reruns on the release candidate, then screenshot review for T-C13, then T-C15 and T-C16 on the current head. |
| Stage D acceptance | `int/project` | QA-02 role | Matrix saved; no PASS on current head; `qa-02-stage-d-matrix.txt` is uncommitted in `agent-a88db9bf0d3effa5d` | Browser runs T-D10-01, T-D10-02, T-D10-03 on the release candidate. Full API PostgreSQL run. |
| Stage F canonical branch | `agent/dev-02/stage-f1-static-checks` and `stage-f/static-checks` | developer-02 and Tech Lead | Both change `api/app/domain/iac_static_checks.py` | Name one canonical branch before either is extended. Stage F is not started. |
| Stage E frontend cleanup | `dev01/stage-e-frontend` | developer-01 | Overlaps `t-c10-states` and `t-c2-other-project` (monitor) | Confirm the overlap is historical before merging. |
| Monitor registry | `work/_monitor/tasks.json` | Senior Tech Lead | Stale since 17:07:35; cycle time 2771 s | Rebuild rows for active branches after reload. The monitor fix is deferred. |
| Local preview | `sbe-platform` containers | Senior Tech Lead | Healthy but built from an older head | Rebuild from the release candidate after the reload. |

## Decisions and gates

- **Conflict to resolve (owner):** `docs/decisions.md` line 143 says Stage E waits for Stage C acceptance. The round-3 merge (`557fc13`) is titled "Stage E before C acceptance". Both cannot stand. Until the owner confirms, Stage E integration stays gated.
- **Owner decisions still open:** Stage G P-1 to P-22, Stage I OD-01 to OD-20, Stage J 10 questions, M4, L2, L6, M12, EPSILON items.
- **Owner-decided, applied in code:** S4 option D, DEF-10 verified-identity rule, backend-authoritative modify identity, `.gitattributes` `*.sh text eol=lf`, `.terraform.lock.hcl` rule.

## Restart

1. Close Claude Code completely.
2. Open a new session in `d:\github-bhupendralabs-slack\terraform-ui\.claude\worktrees\int-project`. Do not open the primary checkout, because it is on the old branch and has only 6 of the 21 agents.
3. Verify registration (see the readiness report).
