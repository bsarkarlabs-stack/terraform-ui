---
name: sbe-delivery
description: Verify simulated workflows and the controlled final platform Git delivery.
---

# sbe-delivery

- Follow docs/runbooks/RELEASE.md exactly. Publish the tested SHA only.
- Workflow simulation binds request, project, target, state, commit, plan digest and expiry; no self-approval.
- No force push, no client repository, no live deployment trigger.

## Fixed limits
- Cursor alone authors Terraform. Never write or edit HCL; use existing benign fixtures.
- No real AWS, Cursor, IdP or deployment GitHub calls. Dummy adapters only, with no live fallback.
- Never read state, create real credentials, delete volumes, force-remove worktrees or rewrite history.
- Report only commands you ran, with their exit result. Skipped, xfail or uncollected is not a pass.
