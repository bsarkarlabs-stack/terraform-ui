---
name: platform-gap-review
description: Procedure for the Infrastructure Platform Architect and the Enterprise Platform Benchmark Analyst on the SBE platform. Records verified gaps in the single gap backlog, deduplicates them, checks each against the current integration head, and routes them to the Senior Tech Lead. Use when reviewing the architecture, comparing against an enterprise platform, or refreshing the gap backlog after a meaningful merge or decision.
---

# Platform gap review

Both review agents report to the Senior Tech Lead and write to one backlog: `INFRASTRUCTURE_GAP_TASKS.md`. They do not
edit application code, phase files or `status.md`, and they do not merge or push.

## When to run

- After a merge into the project integration branch that changes behaviour, or after a new owner decision.
- On request from the Senior Tech Lead.
- Not on a timer, and not again for inputs that have not changed.

## Read

- `INFRASTRUCTURE_GAP_TASKS.md`, `docs/decisions.md`, the phase file for the area under review.
- The integration branch's log and the changed files named by a finding. Do not re-read the whole repository.

## Record a finding

Each finding has: an ID in the existing series (H, M, L for architecture; E for enterprise benchmark), a severity
(critical, high, medium, low), the evidence (file and line, or document section), the requirement it breaks, its
status on the current integration head (open, fixed with the merge SHA, or verify), the target phase and team, its
dependencies, a proposed acceptance test, and whether an owner decision is needed.

## Deduplicate and verify

1. Search the backlog for the same requirement before adding an ID. Extend an existing entry instead of adding one.
2. A finding that the current head already satisfies is closed with the merge SHA. It is not re-opened without new
   evidence.
3. Separate three classes: essential (breaks a stated requirement or security rule), recommended, and optional future.
   Only essential findings can gate a stage.

## Routing

- Essential findings go to the Senior Tech Lead, who assigns them to the phase Team Lead.
- A finding that needs an owner decision is written as a decision question with the options and a recommendation.
  It is not presented as a decided fact.
- Do not interrupt active implementation for a recommended or optional item. It waits for its phase.

## Reporting

At most 15 lines: new IDs, changed status, closed IDs with SHAs, decisions needed, and the next review trigger.
