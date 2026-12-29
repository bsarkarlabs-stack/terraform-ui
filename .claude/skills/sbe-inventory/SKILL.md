---
name: sbe-inventory
description: Review dynamic selectors, inventory provenance and S4 resource routing.
---

# sbe-inventory

- S4: verified source identity permits configuration-only modify with deployment unknown (master 17.15).
- AWS-only observations are import-only. Names and tags are hints, never ownership.
- Selections clear when a parent (account, region, VPC) changes.

## Fixed limits
- Cursor alone authors Terraform. Never write or edit HCL; use existing benign fixtures.
- No real AWS, Cursor, IdP or deployment GitHub calls. Dummy adapters only, with no live fallback.
- Never read state, create real credentials, delete volumes, force-remove worktrees or rewrite history.
- Report only commands you ran, with their exit result. Skipped, xfail or uncollected is not a pass.
