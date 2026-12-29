# Scenario: subnet creation (T-E19-01)

The agent adds one `aws_subnet` resource to an existing stack. `before/` declares the variables and no resource; `after/` adds `aws_subnet.this`.

- Expected changed files: `main.tf` only. Expected outcome: `CodeReady`.
- Data only: no AWS, Git or Cursor call. Placeholders: `vpc-0000test`, `10.0.200.0/24`, `us-east-1a`.
- Validation fixture, not a deployable root stack. No `.terraform.lock.hcl` is included (see the phase file open decision).
