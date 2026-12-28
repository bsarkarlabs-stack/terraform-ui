# Rules: what to do and what not to do

Applies to every phase. Owner decisions are in PLAN_REVIEW.md section 2.

## Always do

- Keep it simple. One way to do each thing. Use enterprise practices in a simple form; no extra services, layers or tools unless the plan needs them. Ask before adding one.
- Change order: update the planning `.md` first (PLAN_REVIEW.md, `docs/decisions.md`, or the phase file), then update `status.md`, then wait for owner review before the next code step.
- Keep `status.md` current after every completed change: what was done, how, evidence, and what is pending.
- Keep API docs and admin surfaces off unless `APP_ENV=local`. Bind dev ports to 127.0.0.1 only.
- Keep all work read-only against AWS until M5 is approved by the owner.
- Use a read-only discovery role for inventory. Record the role name, not credentials.
- Keep one disposable clone per request, created and deleted by the backend.
- Bind every apply to a saved plan file, plan hash, source commit, account, and expiry.
- Run the conflict check before every commit, PR, plan, and apply. Report conflicts; never override them automatically.
- Write audit events for every state change (request, lease, commit, plan, approval, apply, verification).
- Keep the MCP token in an environment variable. Commit only `${env:...}` references.
- Use placeholders in committed examples (`<uat-account-id>`, `<vpc-id>`), never real IDs.
- Pin the Terraform version and commit the provider lock file.
- Use `permissions: contents: read` by default in every workflow; add `id-token: write` only where OIDC is used.
- Run the quality gates listed in each phase file: `/code-review` per milestone, `/security-review` before M4 and M5.
- Record each test result (pass or fail, with output) in the phase file.

## Never do

- Never run `terraform apply` by hand against any account. Apply runs only from the apply workflow.
- Never apply, plan, or write to SBE client accounts or production. Only UAT until M6 is signed off.
- Never read, print, copy, or commit Terraform state, plan files, `.terraform/`, `.env`, or any `*.tfvars` that holds real values.
- Never use `create-cluster.sh` or `destroy-cluster.sh` as a deployment path. They auto-approve.
- Never give the Cursor agent (or the MCP tools) AWS credentials, the apply role, the GitHub write token, or shell execution.
- Never let the browser or the AI supply account IDs, role ARNs, repo paths, or branch names. The backend resolves them from the project registry.
- Never edit `.github/workflows/` or the automation repo from a request. Those change only through owner-reviewed commits.
- Never change GitHub branch protection, rulesets, or environments as part of this project unless the owner asks (see PLAN_REVIEW.md section 3).
- Never push to the automation repo's `main` from automated code. Owner only.
- Never change the Bitbucket source repo or migrate it without the owner's approval (I-1).
- Never copy SBE state, credentials, domains, AMI IDs, or resource IDs into another client's project.
- Never print secrets in logs, prompts, PR text, or the UI. Store references only.
- Never auto-retry a failed apply. Plan a corrective change and ask the owner.
- Never mark a phase done without its test IDs passing.

## When unsure

Stop, write the question in the phase file with `[!]`, and ask the owner. Do not guess account IDs, branch names, or approval rules.
