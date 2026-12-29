---
name: aws-read-only-discovery
description: Rules for read-only AWS discovery (Boto3) in the SBE platform. Use when adding or changing an AWS client call, a discovery service, a per-service operation allowlist, or an AWS test fixture.
---

# AWS read-only discovery rules

- Discovery is read-only. Each AWS service has an explicit allowlist of operations approved in the phase file. Do not
  allow a prefix match such as `Describe*`, `List*` or `Get*` on its own.
- Some reads are always refused, even when a service is allowlisted: secret values (for example `GetSecretValue`),
  decrypted parameters (`GetParameter` with decryption), object content (`GetObject`) and any password or key retrieval.
  A test must prove each refusal.
- Add an operation or a service only by updating the approved allowlist in the phase file first. Then add a test.
- Use moto fixtures. Do not use real credentials, real account IDs, real ARNs or real resource names in code, fixtures
  or logs.
- No credentials are read from code or from a file in the repository. Credentials come from the runtime environment or a
  role reference. Stage D uses fixtures only.
- Output is sanitized: names, types, IDs and addresses. No user data, no variable defaults, and no tag values other than
  `Name`.
- Live AWS discovery is not enabled until the owner authorises a specific account. Do not call AWS from tests.
