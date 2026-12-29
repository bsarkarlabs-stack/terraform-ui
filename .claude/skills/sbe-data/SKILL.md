---
name: sbe-data
description: Change or test PostgreSQL 16, Alembic, leases and SSE durability.
---

# sbe-data

- Exactly one Alembic head. New migration files only; never edit an applied revision.
- Runtime role owns nothing, has no DDL and no blanket DELETE. History tables reject UPDATE and DELETE.
- Claim by compare-and-set in one transaction. Epoch fences stale writers. SSE cursor is the committed platform event id.
- Test on real disposable PostgreSQL 16, never SQLite.

## Fixed limits
- Cursor alone authors Terraform. Never write or edit HCL; use existing benign fixtures.
- No real AWS, Cursor, IdP or deployment GitHub calls. Dummy adapters only, with no live fallback.
- Never read state, create real credentials, delete volumes, force-remove worktrees or rewrite history.
- Report only commands you ran, with their exit result. Skipped, xfail or uncollected is not a pass.
