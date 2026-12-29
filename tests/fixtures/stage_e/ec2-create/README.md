# Scenario: EC2 creation (T-E19-02)

The agent adds one `aws_instance` resource to an existing stack. The AMI comes from a variable (`ami_id`) and is the placeholder `ami-0000test`, never a real image ID.

- Expected changed files: `main.tf` only. Expected outcome: `CodeReady`.
- Data only: no AWS, Git or Cursor call. Placeholders: `subnet-0000test`, `t3.micro`, `pt-test-app-a`.
- Validation fixture, not a deployable root stack. No `.terraform.lock.hcl` is included (see the phase file open decision).
