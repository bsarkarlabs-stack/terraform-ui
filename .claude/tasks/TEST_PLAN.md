# Test plan: SBE AI Terraform Platform

Written for: the owner and anyone who follows up on the phases. Test IDs are used in phase files and in the follow-up log.

## 1. Test levels

| Level | What it covers | Where it runs | Tools (proposed) |
|---|---|---|---|
| Unit | Pure logic: CIDR overlap, state transitions, lease expiry, approval matching, deny-list rules | Local | pytest; Jest or Vitest for UI logic |
| Contract | API request and response shapes (OpenAPI), MCP tool schemas | Local | pytest with schema validation; Zod/TS types for UI |
| Integration | API with PostgreSQL in Docker; MCP with a fake Cursor client; AWS discovery against a mock | Docker Compose | pytest; Postgres container; moto for EC2 describe calls |
| Terraform static | Good and bad HCL fixtures through fmt, validate, tflint, policy scan | Local and CI | terraform, tflint, Checkov or Conftest |
| Workflow | Plan and apply workflows with OIDC, STS check, approval gate | Automation repo test branch | GitHub Actions; throwaway test role in UAT |
| End-to-end | Form to PR to plan to approval to apply to verification on UAT | UAT account only | Manual script plus checklist |
| Negative | Every block and refusal rule | Local, Workflow, E2E | Same tools as above |
| Security | Secret leak scan, dependency scan, auth and tenant checks | Local and CI | `/security-review`; gitleaks; pip-audit or npm audit |

## 2. Environments

- **Local:** Docker Compose (web, api, db). AWS calls go to a mock or to the read-only UAT role on a laptop profile. No write-capable credentials are ever loaded locally.
- **GitHub test:** the automation repo and source repo, with a `test/` branch prefix. Apply is allowed only to a throwaway UAT subnet name (`pt-test-*`).
- **UAT:** AWS UAT account only, after M5 is signed off.
- **Never:** SBE client or production accounts in this test plan.

## 3. Test data

- Fixture VPCs and subnets in `tests/fixtures/` with fake IDs (`vpc-0000test`).
- Good and bad HCL snippets: valid subnet, overlapping CIDR, invalid AZ, `local-exec`, unknown provider, workflow file edit.
- Fake approval records with mismatched hash, commit, account, and expiry.
- No real account IDs, ARNs, or secrets in fixtures.

## 4. Test cases by phase

### Phase M0 (discovery)
- T0-01 Read-only role can list VPCs, subnets, route tables, and AMIs; cannot create or delete (`aws ec2` dry-run or IAM simulate). Expected: list OK, write denied.
- T0-02 `sts get-caller-identity` returns the expected UAT account ID.
- T0-03 OIDC test workflow prints the real `sub` claim; recorded in the phase file.
- T0-04 Trust policy with a wrong `sub` is refused (AssumeRole AccessDenied).

### Phase M1 (portal form)
- T1-01 Form shows only live UAT VPCs from the read-only role.
- T1-02 CIDR not inside the VPC CIDR is rejected by the API (400), with a clear message.
- T1-03 CIDR overlapping an existing subnet is rejected.
- T1-04 AZ not in the target region is rejected.
- T1-05 Browser sends a VPC name, not an account ID; backend resolves the account from the registry.
- T1-06 Request saved with status Pending and an audit event.
- T1-07 Unauthorised user (not in project) gets 403 on every endpoint.

### Phase M2 (queue and MCP)
- T2-01 Cursor (fake client) claims a Pending request; second claim is refused until lease expiry.
- T2-02 Lease expiry returns the request to Pending.
- T2-03 `submit_code_diff` with an expired lease is refused.
- T2-04 MCP call without the bearer token gets 401.
- T2-05 Tool call for another project's request is refused.
- T2-06 Disposable clone is deleted after the request ends (success or failure).
- T2-07 Cursor can read and write only inside the clone path from the lease.
- T2-08 Cursor `mcp.json` header auth works on the installed Cursor version (manual check, recorded).

### Phase M3 (validation)
- T3-01 Valid subnet HCL passes fmt, validate, tflint, policy scan.
- T3-02 Badly formatted HCL fails `fmt -check`.
- T3-03 Invalid reference fails `validate`.
- T3-04 `local-exec` provisioner is rejected by the deny-list.
- T3-05 `data "external"` is rejected.
- T3-06 Change under `.github/` is rejected.
- T3-07 Public `0.0.0.0/0` ingress fails the policy scan.
- T3-08 Errors returned to Cursor are bounded (max lines) and contain no secret-like strings.
- T3-09 A diff that fails validation is never committed (check the branch list after the run).

### Phase M4 (conflict, PR, plan)
- T4-01 Open PR on the same stack directory blocks a new request with a conflict message.
- T4-02 Pending request for the same target and stack blocks a second request.
- T4-03 Active S3 state lock blocks plan with a conflict message.
- T4-04 Plan with base commit not equal to branch head is marked stale; re-plan required.
- T4-05 Plan workflow refuses when STS account differs from the target registry (before `init`).
- T4-06 Plan workflow refuses a wrong state key.
- T4-07 Plan summary (add, change, destroy, replace counts) appears in the portal.
- T4-08 Saved plan artifact is encrypted and not committed to Git.

### Phase M5 (approval and apply)
- T5-01 UAT: clean plan, no conflict, policy allows: apply runs without a human approval record.
- T5-02 SBE target: apply refused without an approval record.
- T5-03 Approval with expired timestamp: apply refused.
- T5-04 Approval bound to plan hash A; plan hash B at apply: refused.
- T5-05 Approval bound to commit A; branch now at commit B: refused, re-plan required.
- T5-06 Apply job from a non-`main` ref: apply role not assumed.
- T5-07 Apply job from a fork or pull request: apply role not assumed.
- T5-08 Apply uses the saved plan file only; no fresh `terraform apply` without a plan.
- T5-09 Plan with a replacement of an existing resource is shown and needs explicit approval.
- T5-10 After apply, read-only verification confirms the subnet exists with the requested CIDR, AZ, and route table.
- T5-11 Audit entry contains actor, request ID, plan hash, commit, run ID, and outcome.
- T5-12 A second apply against the same state key is queued, and the first is not cancelled.

### Phase M6 (pilots)
- T6-01 EC2 stack reads the VPC through remote state; no VPC is created.
- T6-02 EC2 stack uses an IMDSv2-only setting and an encrypted volume (policy scan).
- T6-03 SG port change shows every resource attached to the shared group before approval.
- T6-04 SG change without approval for shared rules is refused.
- T6-05 Full pilot scenarios from architecture section 13.1 pass end to end.

## 5. Security tests (run at M4 and M5)

- S-01 Secret scan on the repo and on logs: no keys, tokens, or ARNs with real account IDs.
- S-02 Prompt and log scan: request payloads do not contain secret references' values.
- S-03 Dependency scan on API and web (pip-audit, npm audit); high findings fixed or accepted by the owner.
- S-04 Tenant isolation: project A user cannot read or claim project B requests.
- S-05 Input fuzzing on the form API (bad types, very long strings, unknown fields) returns 400, not 500.

## 6. Exit rules

- A phase is done only when every test in its section passes, or a failing test is written up with an owner-approved reason.
- Each test result is recorded in the phase file with date, pass or fail, and a short output note.
- A milestone that changes AWS state needs owner sign-off before it is marked done.
