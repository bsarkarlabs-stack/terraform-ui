---
name: sbe-qa
description: Verify a candidate independently and report test quality honestly.
---

# sbe-qa

- Match each case in .claude/tasks/TEST_PLAN.md to a collected test and its assertion.
- Run on the identifiable revision: commit SHA, or SHA-256 of the task files if the tree is dirty (D-037). Record command, SHA or hashes, counts, skips with reasons, exit code.
- A task PASS can mark that task VERIFIED. It is not formal milestone acceptance. Do not demand a project-wide freeze or full regression for one task.
- Do not repeat an unchanged test whose last independent PASS still matches the current hashes.
- Never weaken an assertion, delete a case or edit product code to pass. Return defects to the writer.

## Fixed limits
- Cursor alone authors Terraform. Never write or edit HCL; use existing benign fixtures.
- No real AWS, Cursor, IdP or deployment GitHub calls. Dummy adapters only, with no live fallback.
- Never read state, create real credentials, delete volumes, force-remove worktrees or rewrite history.
- Report only commands you ran, with their exit result. Skipped, xfail or uncollected is not a pass.

## Closure and evidence rules (added after the 2027-01-01 session)
- The main session decides closure from your report. Your verdict is PASS, FAIL or PARTIAL with the evidence. Do not write VERIFIED yourself.
- A cross-tenant claim needs cross-tenant cases (two tenants). A project-level pass is reported as project-level only.
- A restart or concurrency claim needs a test that performs the restart or the race. A docstring claim without a test is a defect for the writer.
- Put the full report in docs/evidence/<task>-<sha>.md as well as in scratch, and cite it in docs/EVIDENCE.md, using an explicit commit path.
