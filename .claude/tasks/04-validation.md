# Phase M3: Terraform validation and deny-list

Goal: no generated diff reaches commit unless it passes format, validate, lint, policy, and deny-list checks.
Blocked by: M2 exit check.

## Scope

- In: validation pipeline run in the clone, deny-list, bounded error output to Cursor, static test fixtures.
- Out: plan (M4), approval (M5).

## Tasks

- [ ] T-3.1 Pin Terraform version (in `.terraform-version`) and tflint version; commit provider lock file rules documented
- [ ] T-3.2 Validation runner: `fmt -check`, `init -backend=false`, `validate`, `tflint`, policy scan (Checkov or Conftest) in order; stops at first failure
- [ ] T-3.3 Deny-list checker (see skill `terraform-validation`): provisioners, external data, unknown providers, `.github/` edits, hardcoded IDs and ARNs
- [ ] T-3.4 Error formatter: max lines, file and rule ID, no secret-like strings
- [ ] T-3.5 Result stored on the request: CodeReady (passed) or NeedsCorrection (failed) with bounded errors
- [ ] T-3.6 Policy rules file: public ingress, encryption, tags; each rule has an ID and a test
- [ ] T-3.7 Fixtures: good and bad HCL under `tests/fixtures/hcl/` with fake IDs

## Tests

- [ ] T3-01 Valid subnet HCL passes all steps
- [ ] T3-02 Bad formatting fails `fmt -check`
- [ ] T3-03 Invalid reference fails `validate`
- [ ] T3-04 `local-exec` rejected
- [ ] T3-05 `data "external"` rejected
- [ ] T3-06 Change under `.github/` rejected
- [ ] T3-07 `0.0.0.0/0` ingress fails policy scan
- [ ] T3-08 Error output bounded and free of secret-like strings
- [ ] T3-09 Failing diff never reaches a branch (check git refs after run)

## Done when

All T3 tests pass in Docker Compose (Terraform, tflint, and policy tool installed in the api image or a tools image); `/code-review` run.

## Log

(date, test ID, result, note)
