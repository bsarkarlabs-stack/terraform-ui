# Design: centralized secrets and credentials

Status: PROPOSED (29 Dec 2026). Owner review pending. No code is written for this design. Build work is spread across Stages D, E, F, G, H and I (section 10). It does not delay Stage C or D closure.

Scope: how the platform obtains, stores, uses, verifies, rotates and revokes every credential it touches. This covers AWS access for discovery, verification and (later) plan and apply, the GitHub connection, the MCP agent session, and the write-only fallback for a static access key.

Related: [decisions.md](../../docs/decisions.md) (items 2 and 3 of the 29 Dec owner decisions), [database.md](database.md) (rule 3, "no secrets in rows"), [auth.md](auth.md), architecture section 11, and phase files [02d](../../.claude/tasks/02d-stage-d-aws-discovery-inventory.md), [02e](../../.claude/tasks/02e-stage-e-cursor-integration.md), [02f](../../.claude/tasks/02f-stage-f-validation-and-local-branch.md), [06](../../.claude/tasks/06-approval-apply.md).

## 1. Principles (must hold in every stage)

1. **Metadata and secrets are separate.** Database rows hold references, status and non-secret labels. They never hold secret values, access keys, session tokens, private keys, or the 12-digit AWS account ID (database rule 3).
2. **Prefer no stored secret.** Use the cheapest method that works, in this order: AWS AssumeRole from an existing identity, a local AWS profile (laptop only), GitHub OIDC (CI only), and last a stored access key (fallback). Section 3 lists them.
3. **Resolve at the moment of use.** A secret is read inside the trusted backend, for one purpose, into memory. It is not written to disk, copied into a workspace, put in an environment that outlives the call, or cached beyond the call. The only exception is an STS session, cached in memory until about 5 minutes before it expires.
4. **Nothing secret goes to these places:** the browser, any API response, MCP tool arguments or outputs, the Cursor workspace, Terraform source or generated code, plan files, ordinary database rows, logs, error messages, or audit events.
5. **Fail closed.** A credential that is missing, expired, revoked, unverified or mismatched is refused. There is no fallback to a broader credential.
6. **Scope every credential.** Each use is bound to a project, a target, an account, a region and a purpose. The purposes are an allowlist (`verify`, `discovery`, and later `plan` and `apply`).
7. **Audit every change, never the value.** Create, verify, rotate, revoke and disconnect each write an audit event with the actor, project, reference label and result.
8. **The coding agent holds no discovery, deployment or source-write credential.** This is architecture section 11 and the MCP rule (decision 3).

## 2. Who holds what

| Holder | May hold | Must never hold |
|---|---|---|
| Browser | Nothing secret. Masked status and labels only. | Any credential, role ARN with external ID, or token |
| FastAPI backend | Resolved credentials, in memory, per call | Long-term keys in its own database |
| Discovery and verify services | `discovery` and `verify` purposes only | `apply` or write purposes |
| Cursor and its workspace | The project-scoped agent session (E23), which is a transport credential | AWS keys, role credentials, GitHub tokens, Terraform state, the MCP token inside a tool argument |
| GitHub Actions | OIDC identity only (no stored AWS key) | Long-lived AWS keys in GitHub Secrets |
| Owner laptop | Local AWS profile or SSO session, and the MCP token in the Windows user environment | Copies in the repository |

## 3. Credential methods

| ID | Method | Used for | Stored in the platform | Stage | Notes |
|---|---|---|---|---|---|
| M1 | AWS AssumeRole from the backend's own identity | Read-only discovery role, verify (Stage D) | Role ARN (non-secret) and the external ID as a secret reference | D | Cross-account roles require an external ID. Session length 1 hour or less. The role has read-only actions only. |
| M2 | Local AWS profile | Laptop pilot, UAT only (Stage D) | Profile name only | D | The SDK's normal chain reads `~/.aws`. The platform copies no key material. Verification is the same as M1. |
| M3 | GitHub OIDC | Plan and apply roles in the automation repository (Stage G) | Role ARN name only | G | No key stored. The trust policy is bound to the exact repository, `main` branch and environment claims (skill `github-oidc-aws`). Separate plan and apply roles. |
| M4 | GitHub App installation token | Source push and workflow dispatch (Stage G) | The App ID and the private key as a secret reference | G | The token lasts 1 hour and is scoped to one repository. Preferred over a personal access token. Works on GitHub Free. |
| M5 | Static access key (fallback) | Only where no role path exists | The key as a secret reference | D (UAT and local only) | Write-only entry. 90-day rotation. Blocked for SBE and client production by default (owner decision 2 in section 11). |
| M6 | Local Git path | Pilot source (Stage D) | Path (already restricted to an allowed root) | D | No credential. The clone-path rule already in force applies. |
| M7 | MCP agent session | Cursor to platform (Stage E) | SHA-256 digest of the session token only | E | Project-scoped, with expiry and revocation (E23). The shared MCP token comes from the Windows user environment (decision 3). |

## 4. Components

### 4.1 Tables (migration after the current Alembic head, verified when D.1 starts)

`secret_references` (new; named as a later revision in database.md):

| Column | Meaning |
|---|---|
| `id`, `project_id` | Composite FK `(project_id)`; `UNIQUE (id, project_id)` |
| `label` | Unique per project |
| `purpose` | `external_id`, `github_app_key`, `access_key_fallback`, `mcp_token_digest` (allowlist) |
| `provider` | `compose_file`, `env` (dev only), `aws_secrets_manager` (Stage I) |
| `locator` | Non-secret name or ARN, admin-only to read. Refused at create if it looks like a raw secret (section 6). |
| `version` | Integer, increments on each successful rotation |
| `value_fingerprint` | HMAC-SHA256 of the value with a server key from the environment. Only the last 4 characters are shown. |
| `status` | `active`, `revoked`, `superseded` |
| `rotated_at`, `rotation_due_at`, `revoked_at`, `last_verified_at`, `last_verify_result` | Sanitized result code only |
| `created_by` | User ID |

Changes to existing tables:
- `aws_accounts`: add `secret_reference_id` (external ID, nullable), `expected_account_ref` (opaque, see decision 1), `last_verified_at`, `last_verify_result`. The current `read_role_ref` stays and stays a name.
- `repository_connections`: replace the free-text `credential_ref` with `secret_reference_id` (nullable for the local path).

Rows never store the resolved value, the account ID, or a raw ARN with an external ID.

### 4.2 Secret provider (Python interface, no new service)

```text
SecretProvider
  get(locator) -> SecretValue        # context manager; not repr-able; no str()
  fingerprint(locator) -> str        # HMAC; used for display and change detection
```

Providers:
- `compose_file`: reads `/run/secrets/<name>` from the Compose `secrets:` mount (read-only, owner-only file mode). Pilot default.
- `env`: reads a named environment variable. Development only. Refused when `APP_ENV` is not `local`.
- `aws_secrets_manager`: Stage I only. It uses the platform's own role, with the KMS key scoped to this secret.

No provider in the pilot is writable from the browser. Stage I adds write-only entry (section 8).

### 4.3 Credential broker (Python module, internal only)

- `broker.aws_session(account_id, purpose)` returns a boto3 session. It checks: the project matches, the account is verified, the reference is `active`, the purpose is allowlisted, and the status is read from the database on every call. It returns a session, never a raw key.
- `broker.git_env(connection_id, purpose)` returns an allowlisted environment dict for one git call. It is built from an allowlist, never from the full process environment. It is removed after the call.
- Only the discovery and verify services import the broker. MCP handlers and routes cannot call `apply`-class functions, and in Stage D the broker has no apply path at all.

### 4.4 Redaction

- A logging filter masks AWS key patterns (`AKIA`, `ASIA`), GitHub token prefixes (`ghp_`, `gho_`, `github_pat_`), PEM headers, `Authorization` headers, and any value the broker has resolved in the current call.
- Error responses carry an error code (`access_denied`, `wrong_account`, `expired`, `not_found`, `revoked`), never a stack trace or an SDK message.

## 5. Verification

Verify is a read-only operation. It runs on demand, and at the start of each discovery run.

1. Resolve the external ID (in memory). Check the reference is `active`.
2. AssumeRole with the role ARN and external ID (M1), or read the local profile (M2).
3. Call `sts:GetCallerIdentity`. Compare the account with `expected_account_ref`. On mismatch, stop with `wrong_account`. Do nothing else.
4. Run one allowlisted read-only probe from the discovery allowlist (D.2).
5. Write `connection_status`, `last_verified_at` and the sanitized `last_verify_result`. Write an audit event.

A repository is verified by checking that the local path lies under the allowed root and is a git repository. Later, for the GitHub App (M4), it is verified by minting a token and reading the repository's metadata.

## 6. Lifecycle

- **Create.** An admin creates a reference with label, purpose, provider and locator. The API refuses a locator that matches a raw-secret pattern (AWS key, GitHub token, PEM header, or a long high-entropy string). The error says to use a name, not a value.
- **Verify.** Section 5.
- **Replace and rotate.** Pilot: the owner updates the value in the provider file, then the admin presses Rotate. The platform reads the new value, computes the new fingerprint, runs verify, and only then sets `version + 1`, marks the old one `superseded`, and records `rotated_at`. If verify fails, the old version stays active. Stage I adds the same flow with the value written through the API.
- **Rotation due.** Access keys (M5) are due 90 days after `rotated_at`. The UI shows a warning 14 days before the due date and shows "rotation due" after it.
- **Revoke.** An admin marks the reference `revoked`. The broker refuses it on the next call, with no cache. Revocation keeps the history. Access keys must also be disabled in IAM by the owner. The platform shows that as a checklist. It does not call IAM to delete keys, because it has no IAM admin rights.
- **Disconnect.** A project-level disconnect marks every linked account and repository connection inactive and revokes their references, as architecture section 11 requires. History is kept.
- **Delete.** No hard delete of a reference that audit events or request history point to. Retire it instead.

## 7. Permissions

Enforced in FastAPI. The UI only hides controls for convenience.

| Action | Viewer | Requester | Project admin | Auditor | Platform admin |
|---|---|---|---|---|---|
| See masked status and labels | Yes | Yes | Yes | Yes | Yes (own projects) |
| See locator and expected account (masked) | No | No | Yes | Yes (masked) | Yes (own projects) |
| Create and edit a reference | No | No | Yes (own project) | No | No |
| Verify, rotate | No | No | Yes (own project) | No | No |
| Revoke, disconnect | No | No | Yes (own project); production needs two admins (owner decision 6) | No | No |
| Read audit events | No | No | Yes | Yes | No |
| View any secret value | Nobody. No reveal function exists anywhere. | | | | |

Cross-project access returns 404, not 403, so that another project's references cannot be detected.

## 8. Backend interfaces (proposed)

All routes are under `/api/v1/projects/{slug}`, use the existing auth dependency, and return the FastAPI error format.

| Method and path | Purpose | Returns |
|---|---|---|
| `GET /secret-references` | List references | Label, purpose, provider, status, version, fingerprint last 4, rotation due. No locator unless admin. |
| `POST /secret-references` | Create a reference | The created reference, without value |
| `POST /secret-references/{id}/verify` | Run verify | `status`, `checked_at`, `error_code` |
| `POST /secret-references/{id}/rotate` | Re-read, verify, then switch version | New version and fingerprint, or the error with the old version kept |
| `POST /secret-references/{id}/revoke` | Revoke | Status |
| `POST /aws-accounts/{id}/verify` | Verify the account connection (section 5) | Connection status and error code |
| `POST /disconnect` | Project disconnect (section 6) | Counts of connections and references changed |
| Stage I only: `POST /secret-references/{id}/value` | Write-only value entry | 204 and the new fingerprint. Body size limit. Never echoed or logged. |

- No endpoint returns a secret value.
- No MCP tool handles credentials. `get_project_context` returns labels and status only.

## 9. Required UI fields

Pages: Project settings (Integrations and Accounts). These fit the existing design and add no new page.

AWS account connection:
- Label, environment (`uat`, `staging`, `production`, `other`), region.
- Expected account: shown masked (last 4). Entered once.
- Credential method: AssumeRole, local profile (UAT, laptop), access key fallback (with a warning), or OIDC (read-only display for plan and apply).
- Read role ARN (admin only).
- External ID: write-only in the pilot, set through the provider file. Shown as a fingerprint.
- Status badge: `unverified`, `verified`, `failed`, `revoked`, `rotation due`. Last verified time. Sanitized error code.
- Actions: Verify, Rotate, Revoke, Disconnect.

Repository connection:
- Label, repository reference, default branch.
- Source method: local path (pilot) or GitHub App (later, disabled until owner approval).
- Status and Verify.

Secret references (admin only):
- Label, purpose, provider, locator, version, fingerprint last 4, created by, rotated at, rotation due, status.
- Actions: Verify, Rotate, Revoke.

States:
- Empty: "Not connected". Shows what the admin must set up.
- Error: the sanitized code and the next step to fix it. No account ID and no SDK message.
- Loading and success: the normal states used across the portal.

Audit tab: create, verify, rotate, revoke and disconnect events, with actor and time. No values.

## 10. Environment options

| Concern | Local Docker (pilot) | Enterprise (future) |
|---|---|---|
| Non-secret configuration | Database rows (section 4.1) | Same |
| Secret values | Compose file secrets in `./secrets/` (gitignored, owner-only mode), mounted read-only | AWS Secrets Manager with a KMS key scoped to the platform's role (if the platform runs in AWS), or the company's vault if it already has one (owner decision 3) |
| Platform's own AWS identity | Owner's local profile or SSO session. No long-term key in the platform. | The platform's task or instance role. No human keys. |
| Cursor to platform | Shared MCP token in the Windows user environment (decision 3), plus the project-scoped session (E23) | Agent sessions with expiry and revocation, then company SSO for agent identity (Stage J) |
| GitHub | Local path (M6) | GitHub App with 1-hour installation tokens (M4). OIDC for Actions (M3). |
| Database encryption | Local disk, not shared | Managed PostgreSQL with TLS and encryption at rest (Stage J) |
| Rotation | Manual, with due-date reminders | Automated where the secret store supports it; manual otherwise |

Recommendation: one `SecretProvider` interface and two real providers (`compose_file` now, `aws_secrets_manager` in Stage I). Add a company vault only if the company already runs one. No separate secret service, no Vault cluster, and no HSM is needed for this scope.

## 11. Open owner decisions

1. **Expected AWS account ID.** The 12-digit ID is an identifier, not a secret. Database rule 3 keeps it out of rows, and D1-1 refuses it in request fields. Recommendation: keep the ID in the provider file, show it masked, and never store it in rows. This needs owner confirmation because it changes what "no IDs in rows" means in practice.
2. **Static access-key fallback.** Recommendation: allowed for local and UAT only, blocked for SBE and client production, 90-day rotation, 14-day warning.
3. **Enterprise secret store.** Recommendation: AWS Secrets Manager with KMS if the platform runs in AWS. Otherwise the company vault. Decide before Stage I starts.
4. **Read role mechanism.** Recommendation: AssumeRole with an external ID for cross-account, read-only actions only. Same-account role only if the platform and the target share an account.
5. **GitHub connection.** Recommendation: GitHub App (works on Free). A fine-grained personal access token is the fallback.
6. **Two-person rule for production.** Recommendation: a second admin must approve replacing or revoking a production credential.
7. **Pilot value entry.** Recommendation: the owner places values in the provider file, and the portal shows only the fingerprint and status. Write-only browser entry waits for Stage I, which keeps a writable provider out of the pilot.

## 12. Tasks and acceptance by stage

Each task is linked to its phase file. Nothing here is built until its stage starts, and the owner reviews it first.

### Stage D (phase 02d, extends D.1)

- [ ] SEC-D1-1 Migration for `secret_references`, and the new columns on `aws_accounts` and `repository_connections`. The revision number is set from the current head when D.1 starts.
- [ ] SEC-D1-2 `compose_file` and `env` providers, and the broker with `verify` and `discovery` purposes only.
- [ ] SEC-D1-3 Verify endpoints for accounts and references, with stubbed STS (no real AWS).
- [ ] SEC-D1-4 Create, list, rotate and revoke endpoints, with the permissions in section 7.
- [ ] SEC-D1-5 Logging filter and error-code mapping.
- [ ] SEC-D1-6 Audit events for create, verify, rotate, revoke and disconnect.

### Stage E (phase 02e, E23)

- [ ] SEC-E1 Agent session tokens stored only as a digest. Expiry and revocation.
- [ ] SEC-E2 MCP outputs contain no secret, token or locator field.
- [ ] SEC-E3 The workspace contains no credential, no broker output and no provider file.

### Stage F (phase 02f)

- [ ] SEC-F1 Validators run with a scrubbed environment (no broker output, no inherited variables).
- [ ] SEC-F2 Environment checks use reference names only, never values.
- [ ] SEC-F3 Validator logs pass the redaction filter.

### Stage G (phase 06 and 04)

- [ ] SEC-G1 GitHub App key as a secret reference. Installation tokens minted per run, scoped to one repository, valid for 1 hour.
- [ ] SEC-G2 OIDC trust policies for plan and apply: exact repository, `main` branch and environment claims. Separate roles per target.
- [ ] SEC-G3 No long-lived AWS keys in GitHub Secrets.

### Stage H (phase 07)

- [ ] SEC-H1 Pilot verifies the target account before any plan. A wrong account is refused.

### Stage I (new phase file, to be written before G starts)

- [ ] SEC-I1 `aws_secrets_manager` provider with a KMS key scoped to the secret.
- [ ] SEC-I2 Write-only value entry endpoint, with body limit and no echo.
- [ ] SEC-I3 Rotation runbook and reminders. Access-key policy from owner decision 2.
- [ ] SEC-I4 Project disconnect flow tested end to end.
- [ ] SEC-I5 Full scan of logs, database dumps, API responses, audit events and workspace files for secret patterns.
- [ ] SEC-I6 `/security-review` of the credential paths.

### Stage J

- [ ] SEC-J1 Company SSO for admin roles (auth.md option A).
- [ ] SEC-J2 Review of encryption at rest and key rotation for the managed database.

### Acceptance tests (all stages)

| ID | Test | Stage |
|---|---|---|
| SEC-T01 | A sentinel secret placed in each provider never appears in API responses, MCP outputs, logs, database rows, audit events, error messages or workspace files | D, E, F, I |
| SEC-T02 | A revoked reference is refused on the next call, with no cache | D |
| SEC-T03 | Verify with a stub that returns another account gives `wrong_account`, and no further call runs | D |
| SEC-T04 | Project A cannot read, verify, rotate or revoke project B's references (404) | D |
| SEC-T05 | Requester and viewer get 403 on verify, rotate and revoke. Auditor reads audit only. | D |
| SEC-T06 | A locator that looks like a raw secret is refused at create | D |
| SEC-T07 | Subprocess environments contain only allowlisted variables | D, F |
| SEC-T08 | Rotation verifies the new value before switching. A failed verify keeps the old version. | D |
| SEC-T09 | Rotation-due warnings are computed and shown | D |
| SEC-T10 | Disconnect makes linked connections inactive and keeps history | D, I |
| SEC-T11 | Every create, verify, rotate, revoke and disconnect writes one audit event with no value | D |
| SEC-T12 | Tests use fixtures and stubs only. No real AWS or GitHub call runs in CI or local tests. Real verification is an owner-approved step, recorded as "awaiting real test". | All |

## 13. Out of scope now

- Implementing any of this. This document is design only.
- A separate secret service, Vault cluster, HSM, or any new container.
- Automatic IAM key rotation or deletion. The owner does that in IAM.
- Any way to reveal a stored value in the browser, now or later.
- Real AWS verification, real GitHub connection, and real OIDC trust. These wait for owner approval.
