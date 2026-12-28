---
name: testing-base
description: Base testing rules for the SBE Terraform platform. Use when writing, running, or reviewing any test (unit, contract, integration, Terraform static, workflow, end-to-end, security), or when recording a test result in a phase file.
---

# Testing base rules

Source of truth for test IDs and cases: `.claude/tasks/TEST_PLAN.md`. This skill says how to write and run them.

## Levels and where they live

| Level | Location | Runner | Command |
|---|---|---|---|
| Unit (web logic) | `web/lib/**/*.test.ts` | Vitest | `npm test` in `web/` |
| Unit (api logic, later) | `api/tests/unit/` | pytest | `pytest api/tests/unit` |
| Contract (api, later) | `api/tests/contract/` | pytest + OpenAPI schema | `pytest api/tests/contract` |
| Integration (api + db, later) | `api/tests/integration/` | pytest + Docker Postgres | `docker compose run --rm api pytest tests/integration` |
| Terraform static | `scripts/check-hcl.sh`, `tests/fixtures/hcl/` | terraform, tflint, policy scan | `bash scripts/check-hcl.sh` |
| Workflow | automation repo, `test/` branches | GitHub Actions | manual trigger, recorded run link |
| End-to-end (UAT only) | checklist in phase file | manual | after owner sign-off only |
| Security | `/security-review`, secret scan, dependency audit | tools | per milestone |

## Test IDs

- Every test that maps to TEST_PLAN.md carries its ID in the name or a comment, for example `// T1-02` or `test("T1-02 CIDR outside VPC range is rejected", ...)`.
- A test with no ID is fine for pure helpers, but a requirement from the plan must have an ID.
- Do not rename an ID. If a requirement changes, add a new ID and mark the old one `superseded` in TEST_PLAN.md.

## Writing a unit test

1. Test behaviour, not implementation. Assert on outputs and error messages a user would see.
2. One behaviour per test. Name the test with the rule it checks.
3. Cover the boundary values: `/15` and `/16`, `/28` and `/29`, the first and last address of a range, an empty string, a value with leading zeros.
4. Negative cases are required for every validation rule (the rule must reject, not only accept).
5. No network, no clock, no real AWS. Fix dates and use fake IDs such as `vpc-0000test` or `vpc-mock-01`.
6. Use fixtures from `tests/fixtures/`. Do not inline large HCL blobs in tests.

## Fixture rules

- Fixtures use fake values only. Never a real account ID, ARN, IP range from the company, or secret.
- Good and bad HCL pairs live together: `valid-*` must pass `fmt`, `validate`, and policy; `bad-*` must fail one named check.
- A fixture that mirrors code (for example `main.tf` vs `SUBNET_MAIN_TF`) must be checked by a test that fails on drift.

## Terraform checks

- `terraform fmt -check` must pass on every fixture and generated `.tf` or `.tfvars`.
- `validate` runs with `-backend=false` and never calls AWS.
- A "bad" fixture must fail for the intended reason. Check the error text, not only the exit code.

## Running and recording

1. Run the narrowest test first, then the full level.
2. Record each result in the phase file's Log: date, test ID, pass or fail, one-line output note.
3. A failing test is never removed to make a phase pass. Write the failure and the fix commit in the log.
4. A phase is done only when all its IDs pass or an owner-approved exception is written in `docs/decisions.md`.

## Security checks inside tests

- No test prints or stores a secret. Use obviously fake strings like `FAKE_TOKEN_FOR_TEST`.
- Logs and error responses are checked for secret-like patterns (S-01, S-02).
- Auth tests (T1-07, T2-04, T2-05, S-04) run as two users in two projects.

## Things not to do

- Do not mock the thing under test.
- Do not add `.only` or `skip` and commit it.
- Do not use `sleep` for timing. Use fake timers or explicit time parameters (lease expiry, T2-02).
- Do not run apply, or any AWS write, from a test.
