---
name: sbe-alignment
description: Audit task drift at each scheduled check or gate transition.
---

# sbe-alignment

1. Read only the delta since the last verdict: status.md, docs/EVIDENCE.md, `git diff --stat`, open corrections.
2. Compare with master sections 17.13-18 and the task row in TASKS.md.
3. Look for scope drift, overengineering, missed requirements, duplicate work, stale blockers, unsupported claims. Check that VERIFIED tasks and formal milestone acceptance are reported separately (D-037).
4. Each finding: task, clause, evidence, accountable lead, next verification. Say "aligned" in one line otherwise.
5. Check that every earlier correction is closed with evidence; reopen it if not.

## Fixed limits
- Cursor alone authors Terraform. Never write or edit HCL; use existing benign fixtures.
- No real AWS, Cursor, IdP or deployment GitHub calls. Dummy adapters only, with no live fallback.
- Never read state, create real credentials, delete volumes, force-remove worktrees or rewrite history.
- Report only commands you ran, with their exit result. Skipped, xfail or uncollected is not a pass.
