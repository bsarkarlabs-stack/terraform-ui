---
name: sbe-cursor
description: Build and test the private MCP boundary and simulated Cursor execution.
---

# sbe-cursor

- Contract: master section 6 and 17.5.
- The reviewed tool set is exact. No shell, raw file, secret, state, AWS mutation, apply or arbitrary status tool.
- Every mutation checks caller, project, target, session, lease, epoch, expiry.
- The test client selects existing fixture revisions. Submit never commits.

## Fixed limits
- Cursor alone authors Terraform. Never write or edit HCL; use existing benign fixtures.
- No real AWS, Cursor, IdP or deployment GitHub calls. Dummy adapters only, with no live fallback.
- Never read state, create real credentials, delete volumes, force-remove worktrees or rewrite history.
- Report only commands you ran, with their exit result. Skipped, xfail or uncollected is not a pass.
