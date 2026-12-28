# Task index: SBE AI Terraform Platform

Source documents:
- [Architecture](../../SBE_AI_Terraform_Platform_Architecture.md) (proposal, v1.0)
- [Plan review and final plan](../../PLAN_REVIEW.md)

Working rules and do / don't list: [RULES.md](RULES.md)
Test plan: [TEST_PLAN.md](TEST_PLAN.md)

## Status legend

- `[ ]` not started
- `[~]` in progress
- `[x]` done and tested (test IDs listed in the phase file)
- `[!]` blocked (reason written next to it)

## Phases (follow in order; a phase starts only when the previous exit check passes)

| File | Phase | Exit check | Blocked by |
|---|---|---|---|
| [01-discovery.md](01-discovery.md) | M0: discovery, repos, OIDC test | Inventory written; OIDC `sub` format recorded | I-1, I-2, I-3 |
| [02-portal-form.md](02-portal-form.md) | M1: portal scaffold, first form | Form lists live UAT VPCs; bad CIDR blocked | M0 |
| [03-queue-mcp.md](03-queue-mcp.md) | M2: request queue, clone, Cursor MCP | Cursor claims a request; diff visible in portal | M1 |
| [04-validation.md](04-validation.md) | M3: Terraform validation and deny-list | Bad diff rejected before commit | M2 |
| [05-pr-plan.md](05-pr-plan.md) | M4: conflict check, PR, GitHub plan | Plan summary visible in portal | M3 |
| [06-approval-apply.md](06-approval-apply.md) | M5: approval, apply on UAT | UAT subnet created; audit entry present | M4 |
| [07-pilots.md](07-pilots.md) | M6: EC2 stack, SG change | Pilot scenarios in architecture 13.1 pass | M5 |
| [02b-stage-b-backend.md](02b-stage-b-backend.md) | Stage B: backend foundation (DB, auth, persistent requests, MCP storage, reliability, SSE, audit) | All B sub-stage tests pass on PostgreSQL; owner review before push | Stage A accepted |
| [02c-stage-c-frontend-integration.md](02c-stage-c-frontend-integration.md) | Stage C: connect the Stage A web pages to the API, live updates, browser tests (plan) | Browser tests T-C1 to T-C14 pass; screenshots reviewed | Stage B acceptance |
| [02d-stage-d-aws-discovery-inventory.md](02d-stage-d-aws-discovery-inventory.md) | Stage D: read-only AWS discovery (Boto3), Terraform source discovery, unified inventory, dynamic selectors, modify from existing resources, MCP inventory tools | Discovery, reconciliation and API tests pass on PostgreSQL; browser tests pass | Stage C acceptance |
| [02e-stage-e-cursor-integration.md](02e-stage-e-cursor-integration.md) | Stage E: real Cursor IDE and MCP integration, agent registration and scope, both request origins, stack context, workspace, heartbeat and lease recovery, diff submission, manual and background execution interface | Simulated tests T-E1 to T-E20 pass; real Cursor tests T-E-real-01 to 03 pass (owner setup) | Stage D acceptance |
| [02f-stage-f-validation-and-local-branch.md](02f-stage-f-validation-and-local-branch.md) | Stage F: static security and path checks, isolated validation workspace, local request branch, conflict check | T-F tests pass; simulated end-to-end passes; real Cursor run passes after Stage E | Stage E simulated tests pass; complete acceptance needs Stage E real tests |
| [08-later.md](08-later.md) | Not scheduled | Owner decides | M6 |

## Open inputs (owner must provide before M0)

- I-1  Terraform source: local path or ZIP, and whether it is on Bitbucket today
- I-2  UAT AWS account ID, region, VPC IDs (read-only inventory only)
- I-3  Cursor plan name, and whether source code may be sent to the model
- I-4  Confirm: branch protection and environment reviewers are not used now; conflict check blocks and does not auto-override

## Done so far

- [x] Private GitHub repo `bsarkarlabs-stack/terraform-ui` created (empty at creation)
- [x] Architecture reviewed; plan written in PLAN_REVIEW.md
- [x] Project skills written under `.claude/skills/` (terraform-validation, github-oidc-aws, portal-approval-and-conflict, mcp-cursor-tools)

## Follow-up protocol

- Each phase file has its own checklist. Update the status legend there, not here.
- When a test fails, write the test ID, the date, the output, and the fix commit in the phase file.
- Do not start a phase whose blocker is open. Write the blocker next to the task with `[!]`.
