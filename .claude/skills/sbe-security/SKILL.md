---
name: sbe-security
description: Review identity, tenant isolation, redaction and release readiness.
---

# sbe-security

- Unknown and unauthorized project lookups return 404 and are audited. Missing identity returns 401.
- Filter list, detail, stream, replay, export and audit the same way.
- Run synthetic secret canaries; keep benign tokenizer and lifetime values valid.

## Fixed limits
- Cursor alone authors Terraform. Never write or edit HCL; use existing benign fixtures.
- No real AWS, Cursor, IdP or deployment GitHub calls. Dummy adapters only, with no live fallback.
- Never read state, create real credentials, delete volumes, force-remove worktrees or rewrite history.
- Report only commands you ran, with their exit result. Skipped, xfail or uncollected is not a pass.
