---
name: portal-approval-and-conflict
description: Enforce portal-side approval and conflict checks for SBE Terraform requests before commit, PR, plan, or apply. Use when implementing or reviewing approval records, the conflict check, plan-hash binding, or the apply job's call to the portal API.
---

# Portal approval and conflict checks

GitHub Free does not enforce branch protection or environment reviewers for private repos. The portal is the enforcement point.

## Conflict check (before commit, PR, and apply)

Key: target (account, region, environment) plus stack directory and state key.

Block and report, never auto-override, if any is true:
- an open PR or unmerged branch changes the same stack directory
- a request for the same key is in Pending, Claimed, CodeReady, AwaitingApproval, or Applying
- the saved plan's base commit is not the current branch head (stale: re-plan)
- an S3 state lock is active
- live inventory already has a resource with the same name, CIDR, or ID

Message format: conflict type, existing request/PR/run ID, and next step (wait, cancel, or re-plan). Requests for the same key are queued one at a time.

## Approval record

Fields: approver identity, request ID, target, source commit SHA, plan hash, expiry (short), decision, timestamp. Write-once. Approval is bound to exactly one plan hash.

- UAT: approval is by policy (no human record needed), but the same bound checks run.
- SBE and production: human approval record required.

## Apply job gate

The apply job (in the automation repo, `main` only) must, before it assumes the apply role:
1. Call the portal API with a short-lived token (stored as an Actions secret).
2. Confirm the approval exists, is not expired, and matches request ID, plan hash, commit SHA, and account.
3. Re-run the conflict check.
4. Only then `sts:AssumeRole` for apply, and apply the saved plan file. Never run a fresh `terraform apply` without a plan file.

If any check fails, exit with a clear reason and do not assume the role.

## Tests to write
- missing approval, expired approval, wrong plan hash, wrong commit, wrong account: each refused
- conflict with open PR, pending request, or state lock: blocked with message
- plan hash changes between plan and apply: refused
