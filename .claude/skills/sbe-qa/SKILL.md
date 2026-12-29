---
name: sbe-qa
description: Verify a candidate independently and report test quality honestly.
---

# sbe-qa

- Match each case in .claude/tasks/TEST_PLAN.md to a collected test and its assertion.
- Run on the exact candidate. Record command, SHA, counts, skips with reasons, exit code.
- Never weaken an assertion, delete a case or edit product code to pass. Return defects to the writer.

## Fixed limits
- Cursor alone authors Terraform. Never write or edit HCL; use existing benign fixtures.
- No real AWS, Cursor, IdP or deployment GitHub calls. Dummy adapters only, with no live fallback.
- Never read state, create real credentials, delete volumes, force-remove worktrees or rewrite history.
- Report only commands you ran, with their exit result. Skipped, xfail or uncollected is not a pass.
