---
name: development-progress-audit
description: Lightweight progress monitoring for the SBE multi-agent workflow (Senior Tech Lead, phase Team Leads, developers, senior developers, QA, reliability). Use when checking agent and task status, or detecting stalled, blocked, idle or conflicting work, file ownership or worktree overlaps, scope or dependency violations, repeated retries, or long commands that may be stuck. Routine checks run as a script with no AI calls. Read-only: never edits code, stops processes, removes worktrees, merges or pushes.
---

# Development progress audit

Scope: the multi-agent development workflow only. This is not product architecture and adds no service.
Rules that bind agents: `.claude/tasks/ORCHESTRATION.md`.

## Who runs what

- The **Senior Tech Lead** runs the commands below and posts the four-minute report. The **progress-auditor** agent
  only reads the output files and the registry, and it gives the findings for each cycle. It never runs a script,
  writes a file, or changes a process. Phase Team Leads read their own team's rows in the registry.

## Commands (Tech Lead only, repository root)

- One check: `api\.venv\Scripts\python.exe .claude\skills\development-progress-audit\scripts\audit.py check`
- Every 120 seconds: `api\.venv\Scripts\python.exe .claude\skills\development-progress-audit\scripts\audit.py watch --every 120`
  (start it in the background and keep its task id, so it can be stopped later)
- Offline replay of a saved state: `... audit.py classify <state.json>` (prints, writes nothing)
- Tests: `api\.venv\Scripts\python.exe -m unittest discover -s .claude\skills\development-progress-audit\tests -v`

## Inputs

- Task registry `work/_monitor/tasks.json`, kept by the leader. One compact entry per task. Format in
  [reference/procedures.md](reference/procedures.md).
- Git worktrees and branch file lists, uncommitted file names, minutes since last commit (read through WSL git).
- Names and elapsed minutes of tool processes (node, python, docker). Never command lines, never file contents.

## Outputs (`work/_monitor/`, git-ignored)

- `summary.json`: compact observed status per task (the checkpoint).
- `alerts.json`: new alerts only, with `invoke_auditor`. The only file an AI reviewer reads.
- `alert-state.json`: open alerts and cooldown memory.

## Rules

1. Scripts do routine checks. Invoke the progress-auditor agent only when `invoke_auditor` is true, and give it
   `alerts.json` plus the named task entries.
2. Report new findings and status changes only. A repeated alert is suppressed for 30 minutes. A resolved alert is
   reported once.
3. A long build, test or Docker step with a live process is `active`, not hung. `idle` needs no tool process and no
   commit for 30 minutes.
4. Do not re-read the repository. Read only the changed files, the task entries and the log section a finding names.
5. Do not repeat an analysis unless its inputs changed.
6. Never modify code, stop a process, remove a worktree, merge or push. The Tech Lead decides and acts.

## Reuse

- Test style: `testing-base` skill (fixtures, fixed clock, no sleep, behaviour-named tests).
- Done, ownership and review rules: `.claude/tasks/ORCHESTRATION.md`.

## Reference

- Lifecycle, cadence, registry format, leader and auditor procedure: [reference/procedures.md](reference/procedures.md)
- Alert types, severity and recommended action: [reference/anomaly-types.md](reference/anomaly-types.md)
