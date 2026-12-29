# Phase M6: pilots (UAT only)

Goal: prove the flow on two more real cases from architecture section 13.1.
Blocked by: M5 exit check and owner sign-off.

## Tasks

- [ ] T-6.1 EC2 new root stack (`17-ec2`-style, name to confirm): reads VPC and subnet through remote state; instance profile; IMDSv2 only; encrypted EBS; separate state key
- [ ] T-6.2 Policy rules for EC2: IMDSv2, encryption, no public IP unless requested, tags
- [ ] T-6.3 SG port change form: shows all resources attached to the shared security group before submit
- [ ] T-6.4 Shared-rule change requires explicit owner approval, even in UAT
- [ ] T-6.5 Run pilot scenarios 1 to 3 from architecture section 13.1 end to end; record run links

## Tests

- [ ] T6-01 EC2 stack uses remote state; no VPC created
- [ ] T6-02 Policy scan passes IMDSv2 and encryption rules
- [ ] T6-03 SG impact view lists every attached resource
- [ ] T6-04 Shared-rule change without approval refused
- [ ] T6-05 Pilot scenarios 1 to 3 pass end to end

## Done when

All T6 tests pass; run links and audit entries recorded; owner decides whether to start SBE planning (not apply).

## Log

(date, test ID, result, note)

## Terraform import pilot: Stage H part (owner direction 29 Dec 2026)
- [ ] H-IMP-1 End-to-end import pilot on the approved stack: discover, check eligibility, create the import request, generate configuration with Cursor, validate, approve, import, verify the state, update ownership.
- [ ] H-IMP-2 Acceptance: no real import runs before the owner approves the target account, and the pilot uses sanitized sample source until the data-sharing check in decisions.md is verified.
## Secrets: Stage H part (proposed 29 Dec 2026, owner review pending)
Design: [secrets-and-credentials.md](../../docs/design/secrets-and-credentials.md) section 12.
- [ ] SEC-H1 Before any plan in a pilot, the target account is verified (STS, expected account). A wrong account is refused and nothing runs (SEC-T03).
