# D-042 proposal: task-level VERIFIED with dependency validation

Status: APPROVED by the owner on 2026-12-31 and in force. Implemented in the commit that adds `docs/CHECKPOINT.md` section 9. Nothing in `docs/decisions.md`, `docs/TASK_REGISTER.md`, `TASKS.md`, `RELEASE.md` or the feature flags has changed for this proposal. Implementation waits for the owner's approval.

Written for: the owner (user) and Naina Kapoor, who verifies process claims.

## 1. Problem

D-037 (user directive 16:41) says a task is VERIFIED after: implementation, its required targeted tests, **dependency validation**, and independent QA on an identifiable revision. It does not say a dependency must itself be VERIFIED.

The register and status files apply a stricter reading: a task whose listed dependency is not VERIFIED is recorded as "QA PASS, VERIFIED withheld". That reading was applied after Naina's alignment audit (V1–V9) and was never written as a decision. As a result, C-F tasks with passing QA sit at 0/19 VERIFIED. This proposal makes the intended meaning explicit.

## 2. Proposed decision (D-042)

**Task VERIFIED** requires all of:

1. **Implementation** on a committed SHA, with no open defect in the task's own scope.
2. **Targeted tests** of the task: every required case in the task's test-plan entry passes (PASS, not skip, xfail or fixme), run independently on that SHA, or on recorded file hashes if the tree is dirty.
3. **Dependency validation**: for each dependency named in the task's Dependency column (TASKS.md / register):
   - the dependency has an independent QA PASS, and
   - that PASS was on a commit that is an ancestor of the task's SHA, or on file hashes that still match the dependency's files at the task's SHA.
   - A dependency does **not** need to be VERIFIED itself. A dependency that is Failed, or has an open defect that touches this task's path, blocks the task.
4. **Independent QA** on the identifiable revision (D-037 unchanged).

**Milestone ACCEPTED** is unchanged: phase milestone only, requires every included task VERIFIED (or its flag off), full API and desktop regression, one migration head, upgrade path tests, and the security pack.

**Release gates** (`staging`, `uat`, `main`) are unchanged. `docs/runbooks/RELEASE.md` already states that a task VERIFIED is not the staging gate.

Unchanged rules, stated for clarity:
- A skip, xfail or fixme is not a pass.
- Feature flags default OFF (D-035). Incomplete features stay flagged off.
- Security pack runs always (D-030).
- Full regression runs at milestones (D-030).
- Unchanged tests are not repeated (D-037).

## 3. Keeping historical evidence valid

A historical PASS is reused only when **all** of these still hold, and the evidence entry records each one:

| Condition | How it is checked |
|---|---|
| Task implementation unchanged | SHA-256 of the task's files equals the hash in the PASS record |
| Each dependency unchanged | SHA-256 of the dependency's files equals its PASS record, or the dependency is re-QA'd |
| Test cases unchanged | Test file hashes and case IDs equal the record |
| Environment equivalent | Alembic head, container image digest, feature flag states, and DB role setup equal the record |

If any condition differs, only the affected cases are re-run. Cases whose inputs did not change keep their PASS. A change to a shared file (for example `requests_db.py`, `inventory.py`, the auth layer) re-runs the targeted cases of every task whose files import or depend on it.

## 4. Affected regression for VERIFIED tasks

Once a task is VERIFIED, a later commit can break it. The proposal adds:

- A later commit that changes a VERIFIED task's files, or a file on which it depends, must list the affected VERIFIED tasks in its commit message or evidence entry.
- Those tasks' targeted cases are re-run before the commit is treated as QA PASS.
- Unrelated VERIFIED tasks are not re-run until the next milestone (full regression, D-030).

## 5. Impact

| Area | Effect |
|---|---|
| Quality | Tasks close earlier on their own evidence. Risk: a later change silently breaks a closed task. Mitigated by section 4 and by the milestone regression. |
| Regression | Milestone full regression unchanged. Fewer repeated tests for unchanged tasks. |
| Security | Security pack unchanged, runs always. Tenant-isolation and actor-scoped cases (D-039, D-041) re-run when auth, actor or route files change. |
| Integration | Dependencies are still validated, now by QA evidence instead of by status label. |
| Release | Unchanged. `uat` to `main` still needs all approved phases accepted, full E2E, performance and comprehensive security. |
| Reporting | VERIFIED count rises earlier. Each VERIFIED entry must name its SHA, so the count is not read as acceptance. |

## 6. Options considered

1. **Keep the current strict reading.** Safest reading of the old text, but C-F tasks cannot close individually even with passing QA. Not recommended.
2. **Drop the dependency check.** Fast, but a task can be closed on a base that another task has broken. Rejected.
3. **Recommended: dependency QA PASS on an ancestor SHA (section 2).** Keeps integration evidence, removes the label-based wait.

## 7. Effect on the current A–D tasks (for the owner's judgment, not a closure)

Today nothing in A–D can be VERIFIED under either reading, because the blockers are missing QA evidence and not the status rule:

| Blocker | Under current rule | Under D-042 |
|---|---|---|
| R03 (Aman container) | Open | Open. Its QA PASS is needed as a dependency of A01 and B01 |
| A01 (Ritu browser) | Open | Open. Its QA PASS is needed for B01 |
| B01 | Blocked by R03, A01. Also 2 skips | Blocked by R03, A01 QA PASS. The 2 skips must be resolved before PASS |
| B02 | Open, dependency B01 | Needs B01 QA PASS |
| D01 | Blocked by C01, B02. Evidence on old hash | Needs C01 and B02 QA PASS on current hash |
| A02, A03 | Failed verification | Need Ritu browser QA on d04b103 / 9bd0a78 |
| C02 | Browser FAIL | Needs fresh-stack run and QA PASS |

So D-042 changes when a task can close, not whether the evidence is required.

## 8. Implementation plan after approval (not started)

1. Add D-042 row to `docs/decisions.md` (no change to D-037 text, mark D-037 "refined by D-042").
2. Update `docs/TASK_REGISTER.md` legend lines 14–15: VERIFIED definition, remove "VERIFIED withheld" convention, add the dependency-evidence field.
3. Update `TASKS.md` note on the Dependency column: a QA-PASS dependency on an ancestor SHA.
4. Add the hash and environment fields to the evidence entry template in `docs/EVIDENCE.md`.
5. Re-label existing "VERIFIED withheld" rows to their true state with the evidence each one still needs. No row is marked VERIFIED by this change alone.

Steps 1–4 are docs only. No code, test or flag changes.

## 9. Questions for the owner

1. Dependency standard: is "QA PASS on an ancestor SHA" acceptable, or do you want "same file hashes" only?
2. Affected-regression list: should the PM list affected VERIFIED tasks in each commit, or should QA compute them?
3. Reversal: keep the rule until a later directive, as with other decisions?

## 10. Approval

Approve: [ ]  Approve with changes: [ ]  Reject: [ ]

Owner signature / date: ______________________
