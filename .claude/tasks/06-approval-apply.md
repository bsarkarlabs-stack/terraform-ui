# Phase M5: approval and apply (UAT first)

Goal: first real change to AWS, in UAT only, applied from the saved plan with all gates enforced by the portal and the apply job.
Blocked by: M4 exit check, security review, and explicit owner sign-off to make AWS changes.

## Scope

- In: approval record, policy engine (UAT auto-apply rule, SBE and production approval), apply workflow in automation repo, verification, audit.
- Out: SBE and production (until M6 is signed off and the owner decides).

## Tasks

- [ ] T-5.1 Approval model: request ID, approver, target, commit SHA, plan hash, expiry, decision; write-once
- [ ] T-5.2 Policy file (YAML): UAT auto-apply allowed for stacks listed; SBE and production require approval
- [ ] T-5.3 Approval endpoints: approve and reject; approval bound to one plan hash
- [ ] T-5.4 Apply workflow in automation repo, `main` only; first step calls portal API to verify approval (or policy auto-apply) and conflict check
- [ ] T-5.5 Apply role trust: automation repo `refs/heads/main` only (see skill `github-oidc-aws`)
- [ ] T-5.6 Apply step: download saved plan, verify hash, `terraform apply <planfile>` only
- [ ] T-5.7 Replacement detection: if plan has any replace action, require explicit approval even for UAT
- [ ] T-5.8 Read-only verification after apply: subnet exists with CIDR, AZ, route table
- [ ] T-5.9 Audit events: approval, apply start, apply result, verification result, with run ID and commit
- [ ] T-5.10 Per-key lock: second apply on same state key queued; running apply is never cancelled
- [ ] T-5.11 Failure handling: no automatic retry; failure opens a corrective-plan task for the owner

## Tests

- [ ] T5-01 UAT clean plan, no conflict, policy allows: applies without approval record
- [ ] T5-02 SBE target: apply refused without approval
- [ ] T5-03 Expired approval: refused
- [ ] T5-04 Plan hash mismatch: refused
- [ ] T5-05 Commit mismatch (branch moved): refused, re-plan
- [ ] T5-06 Non-`main` ref: apply role not assumed
- [ ] T5-07 Fork or pull request: apply role not assumed
- [ ] T5-08 Apply uses saved plan only
- [ ] T5-09 Replacement requires explicit approval
- [ ] T5-10 Post-apply verification passes
- [ ] T5-11 Audit entry complete
- [ ] T5-12 Second apply queued; first not cancelled
- [ ] S-03 Dependency scan on api and web
- [ ] S-04 Tenant isolation re-tested

## Done when

All T5 and S tests pass; one real UAT subnet created and verified with the run link recorded; owner signs off in `docs/decisions.md`.

## Log

(date, test ID, result, note)

## Terraform import: Stage G part (owner direction 29 Dec 2026)
- [ ] G-IMP-1 The import plan runs in GitHub Actions and is checked before execution: only import blocks, with no create, update, destroy or replace. Any other change blocks the run.
- [ ] G-IMP-2 Human approval is required before execution. The approval record binds the plan hash, commit and expiry, as for any apply.
- [ ] G-IMP-3 After execution, the platform verifies the Terraform state. Only then does the dashboard change ownership to managed. Audit history, plan references and commit tracking are kept.
- [ ] G-IMP-4 Tests: T-G-IMP-01 a plan with a destroy or replace is blocked; T-G-IMP-02 ownership stays unchanged until state verification passes.

## Secrets and credentials: Stage G part (proposed 29 Dec 2026, owner review pending)
Design: [secrets-and-credentials.md](../../docs/design/secrets-and-credentials.md) section 12.
- [ ] SEC-G1 GitHub App key held as a secret reference. Installation tokens are minted per run, scoped to one repository, and valid for 1 hour (M4).
- [ ] SEC-G2 OIDC trust for the plan and apply roles uses exact repository, `main` branch and environment claims, with a separate role per target (M3, skill `github-oidc-aws`).
- [ ] SEC-G3 No long-lived AWS key in GitHub Secrets. Test: a scan of the automation repository and its workflow settings finds no key pattern.