# Dummy integrations

| Boundary | Local double | Rule |
|---|---|---|
| AWS inventory | sanitized PostgreSQL snapshots and fixture reader | no boto3 client with real credentials |
| Cursor | test MCP client submitting pre-existing benign fixtures | never generates HCL |
| GitHub Actions | in-process fake workflow runner and local bare Git | no network dispatch |
| IAM / OIDC | fake identity provider in the test profile only | refused when APP_ENV is not local |
| Terraform plan/apply | recorded synthetic summaries | never labelled as a real plan |
| Secrets | opaque references | no values |

Every double is selected explicitly, has no live fallback and is labelled "simulated" in UI, events and reports.
