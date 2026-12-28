# Phase M4: conflict check, commit, PR, GitHub plan

Goal: a validated diff becomes a branch and PR, and GitHub Actions produces a saved plan whose summary the portal shows. Still no apply.
Blocked by: M3 exit check; I-4 confirmed.

## Scope

- In: conflict check, backend-owned commit and push, PR creation, plan workflow with OIDC, plan summary, encrypted plan artifact.
- Out: approval and apply (M5).

## Tasks

- [ ] T-4.1 Conflict check service (see skill `portal-approval-and-conflict`): open PR, pending requests, stale plan, state lock, live resource clash
- [ ] T-4.2 Per-key queue: one request per target and stack at a time
- [ ] T-4.3 GitHub App or fine-grained token held by backend only; scopes: contents write and pull requests write on source repo
- [ ] T-4.4 Commit to branch `req/<request-id>`; commit message with request ID and Co-Authored-By line for AI-generated commits
- [ ] T-4.5 Open PR; PR body lists request ID, target, stacks, validation results, and "plan pending"
- [ ] T-4.6 Plan workflow in automation repo (dispatched by backend with request ID, branch, commit SHA): checkout exact commit, OIDC to plan role, STS account check, `terraform init` with S3 backend, `plan -out`, encrypt and upload artifact
- [ ] T-4.7 Plan summary parser: add, change, destroy, replace counts; no raw values
- [ ] T-4.8 Backend receives run status and summary via callback (token-authenticated); stores run ID and summary
- [ ] T-4.9 Plan artifact encrypted (KMS) in an S3 bucket owned by the platform, with a retention rule; never in Git
- [ ] T-4.10 Plan role and plan workflow tested with the `github-oidc-aws` checklist

## Tests

- [ ] T4-01 Open PR on same stack blocks new request
- [ ] T4-02 Pending request for same target and stack blocks second request
- [ ] T4-03 Active state lock blocks plan
- [ ] T4-04 Stale plan (base commit not branch head) marked and re-plan required
- [ ] T4-05 Plan refused when STS account differs from registry
- [ ] T4-06 Plan refused for wrong state key
- [ ] T4-07 Plan summary shows counts and appears in portal
- [ ] T4-08 Plan artifact encrypted and absent from Git
- [ ] S-01 Secret scan on repo and logs
- [ ] S-02 Prompt and log payload scan

## Done when

All T4 and S-01, S-02 pass; `/security-review` run before M5 starts.

## Log

(date, test ID, result, note)
