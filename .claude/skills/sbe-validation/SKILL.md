---
name: sbe-validation
description: Check Stage F controls and offline validation without rewriting HCL.
---

# sbe-validation

- Master 17.14 order: pre-init checks, sandbox, pinned lint and scan, fmt -check, offline init, validate.
- Inspect any script before running it. A missing tool is an explicit failure, never a pass.
- Exactly one local req/<code> commit per accepted revision; no remote push.

## Fixed limits
- Cursor alone authors Terraform. Never write or edit HCL; use existing benign fixtures.
- No real AWS, Cursor, IdP or deployment GitHub calls. Dummy adapters only, with no live fallback.
- Never read state, create real credentials, delete volumes, force-remove worktrees or rewrite history.
- Report only commands you ran, with their exit result. Skipped, xfail or uncollected is not a pass.
