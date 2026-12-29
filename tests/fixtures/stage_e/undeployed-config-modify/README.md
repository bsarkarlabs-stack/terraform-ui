# Scenario: modification of a Git-defined, undeployed resource (configuration only)

The resource `aws_cloudwatch_log_group.app` is defined in Git but has never been deployed, so no state exists. The agent changes `retention_in_days` from 30 to 90 in the configuration only. No plan or apply is involved.

- Expected changed files: `main.tf` only. Expected outcome: `CodeReady`.
- Data only: no AWS, Git or Cursor call. Placeholder: `/pt-test/app`.
- Validation fixture, not a deployable root stack. No `.terraform.lock.hcl` is included (see the phase file open decision).
- The task list gives no test ID for this scenario; it is data for a later task.
