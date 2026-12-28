---
name: github-oidc-aws
description: Set up or review GitHub Actions OIDC trust to AWS roles for the SBE platform (plan role and apply role). Use when writing or checking an IAM trust policy, a workflow that assumes a role, or the OIDC sub claim format.
---

# GitHub Actions OIDC to AWS

Two roles, never shared:

- **Plan role:** read state, read-only AWS reads, write only the plan artifact path. Trusted from the automation repo and the source repo, for plan workflows only.
- **Apply role:** write AWS resources. Trusted only from the automation repo on `main`. Never trusted from source-repo branches, pull requests, or forks.

Before writing any trust policy:

1. Run a throwaway workflow that prints the token's `sub` claim (use `actions/github-script` or `aws-actions` debug step). Record the exact format for each repo.
2. Known formats (verify against step 1):
   - branch: `repo:OWNER/REPO:ref:refs/heads/BRANCH`
   - environment job: `repo:OWNER/REPO:environment:NAME`
   - pull request (no environment): `repo:OWNER/REPO:pull_request`
   - tag: `repo:OWNER/REPO:ref:refs/tags/TAG`
   - repos created after 15 July 2026 (or opted in) may use immutable IDs: `repo:OWNER@ID/REPO@ID:...`. Match the format the repo actually emits.
3. Trust policy conditions: `StringEquals` on `token.actions.githubusercontent.com:aud` = `sts.amazonaws.com`, and `StringEquals` on `:sub` with the exact value. Avoid `StringLike` with `*`.
4. Session names and max duration: keep session duration short (for example 15 minutes for plan, 30 for apply).

Workflow rules:
- Call `aws sts get-caller-identity` and compare the account with the target registry before `terraform init`.
- Use `permissions: id-token: write` only in jobs that need it. Default `contents: read`.
- Never interpolate request inputs into shell commands. Pass them as environment variables and validate against the registry.
- Pin the Terraform version and use the committed lock file.

Review checklist:
- [ ] Apply role trust is limited to the automation repo, `refs/heads/main`.
- [ ] No wildcard in `sub`.
- [ ] Plan role cannot write state or resources.
- [ ] Trust policy was tested with the real `sub` value from step 1.
