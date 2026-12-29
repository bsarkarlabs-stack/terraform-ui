# Scenario: security group port change (T-E19-03)

The agent changes `from_port` and `to_port` of the existing rule `aws_security_group_rule.app_ingress_app` from 8080 to 8443. The `aws_security_group.app` resource and the rule `app_ingress_https` must stay unchanged. The `aws_security_group` catalog setting is not changed by this scenario.

- Expected changed files: `main.tf` only. Expected outcome: `CodeReady`.
- Data only: no AWS, Git or Cursor call. Placeholders: `vpc-0000test`, `10.0.0.0/16`, `pt-test-app-sg`.
- Validation fixture, not a deployable root stack. No `.terraform.lock.hcl` is included (see the phase file open decision).
