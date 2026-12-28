---
name: terraform-validation
description: Validate AI-generated Terraform changes in the SBE platform before any commit. Use when checking a Cursor-produced diff, adding a validation step, or deciding whether a diff may be committed.
---

# Terraform validation for generated diffs

Run in this order, in the disposable clone for the request. Stop at the first failure and return bounded errors to the request so Cursor can correct them.

1. `terraform fmt -check -recursive` on the changed stack directories.
2. `terraform init -backend=false` then `terraform validate` (no backend, no AWS calls).
3. `tflint` with the repo's `.tflint.hcl`.
4. Policy scan (Checkov or Conftest). Fail on new public ingress, unencrypted storage, or missing tags.
5. Deny-list scan over changed files. Reject if any of these appear:
   - `provisioner "local-exec"` or `"remote-exec"`
   - `data "external"` or `data "http"`
   - providers or modules not on the approved list
   - any change under `.github/`, the automation repo, or backend/state configuration
   - hardcoded account IDs, role ARNs, or secret values

Rules:
- Never run `terraform plan` or `apply` in this step. Plans run only in GitHub Actions with the plan role.
- Never read or print state files.
- Report errors with file, line, and rule ID. Do not echo secret-looking values.
- A passing run only means "eligible to commit". The conflict check and approval gates still apply (skill `portal-approval-and-conflict`).

See also: skill `github-oidc-aws`, plan section 3 and 5.
