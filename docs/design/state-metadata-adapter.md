# Design: H1 trusted read-only Terraform state metadata adapter (Stage G)

Status: **design only, not implemented.** Written 29 Dec 2026 on the base commit `4a4f07b`. Every open owner decision in
this document is marked **PENDING**. No code, migration, route or tool is added by this document. Nothing here changes
an owner decision; it proposes how the H1 and S4 rules are implemented in Stage G.

Sources:
- `docs/decisions.md`, decision 8 (S4, 29 Dec 2026): Stage D reads no Terraform state. Stage G may use authorized,
  sanitized state metadata. Raw state is never exposed to the Cursor Agent and never stored in the application database.
- `docs/decisions.md`, "Architect review findings" item 1 (H1, 29 Dec 2026): names and tags are never proof of Terraform
  ownership. Stage G adds a trusted, read-only state metadata adapter that verifies Terraform address to AWS identity.
- `.claude/tasks/02h-architecture-gap-tasks.md`: the state-reading import check is held back and needs an owner decision.
- `.claude/tasks/02d-stage-d-aws-discovery-inventory.md`: D.4 reconciliation (D4-1 to D4-7), three status fields (D4-3).
- `api/app/domain/inventory_verification.py`: the DEF-10 verified-identity gate on every inventory read path.
- `docs/design/secrets-and-credentials.md`: M1 (AssumeRole with external ID), broker rules, Stage G secrets (SEC-G1 to G3).
- `.claude/tasks/06-approval-apply.md`: G-IMP-3 and G-IMP-4 (ownership changes only after state verification).

No separate Stage G design file exists at the base commit. This document is the first Stage G design for H1.

## 1. Problem

Stage D can say `deployed` or `not_deployed` only from an AWS scan, and `managed` only from a complete Git source scan
with a stack and a Terraform address. Stage D has no way to prove that a Terraform address (for example
`aws_subnet.app` in stack `network`) is the same AWS resource as an inventory item. D4-1 falls back to a tag `Name`
match, which gives at most `not_verified`.

Stage G needs stronger evidence before it can:
- change ownership to `managed` after an import (G-IMP-3),
- show a verified deployment status for an item created by Terraform, and
- refuse a plan or apply whose target identity is not proven.

The adapter provides that evidence. It reads only identity fields from the Terraform state of one stack, checks them
against the verified source address and the verified AWS account and region, and returns a verdict. It never returns or
stores the state.

## 2. Scope

In scope (design):
- The metadata allowlist (what is read).
- The address-to-identity verification procedure.
- The verdict vocabulary and the fail-closed rules.
- Where the adapter runs, what it may touch, and what it may persist.
- Credentials (references only).
- Acceptance tests (fixtures and stubs only).

Out of scope:
- Any change to the Stage D discovery allowlist, the import workflow (Stage G-IMP tasks), the GitHub plan and apply
  workflow, or the Terraform source files.
- Any live AWS, GitHub, Cursor or state-backend call. Live checks need a later owner authorisation.
- Stage I secrets provider work.

## 3. What the adapter reads

### 3.1 Principle

The adapter reads the state file as bytes from the state backend, parses it in memory, and keeps only the fields in the
allowlist below. Every other field is discarded at parse time, not filtered later. A parser that does not know a field
does not copy it.

### 3.2 Allowlist (identity fields only)

| Field in the state file | Kept for | Notes |
|---|---|---|
| `resources[].mode` | Filter | Only `managed`. `data` blocks are ignored. |
| `resources[].module` | Address | The module path, for example `module.network`. Empty for the root module. |
| `resources[].type` and `resources[].name` | Address | The resource type and local name. |
| `resources[].instances[].index_key` | Address | The `count` index or `for_each` key. Only the key is kept. Strings are compared, not shown. |
| `resources[].instances[].attributes.<identifier>` | Identity | Only the identifier attribute listed for that resource type in the allowlist of resource types (section 3.3). For example `id`. |
| `resources[].instances[].attributes.arn` | Identity check | Used in memory to read the account, region and service parts, then discarded. Never stored or returned. |
| `serial` (integer) | Freshness | Compared with the last verified serial (see PENDING P6). |
| `terraform_version` | Compatibility | Only to refuse unknown state formats. Not stored. |
| `format_version` | Compatibility | Refused if not in the supported list. |

### 3.3 Resource types

The first release reads only the resource types that the Stage D discovery allowlist already covers (EC2 and the other
types in the closed Stage D allowlist). Each type has one identifier attribute, written in the allowlist file with a test.
A type that is not in the list makes that address `not_verified` with reason `type_not_allowlisted`. Adding a type is an
owner-approved change to the allowlist, not a parser change (PENDING P5).

### 3.4 Never read or kept

- `attributes` other than the listed identifier and `arn`. This includes every tag, `user_data`, passwords, keys,
  connection strings, IP addresses and any other provider value.
- `sensitive_attributes`, `outputs` (values and sensitivity), `check_results`, backend configuration, `lineage`
  (not stored; only a per-run fingerprint, section 5.3), provider configuration and any `private` field.
- Any value of a `sensitive` attribute, even when it is an identifier.
- The 12-digit account ID. It is compared in memory with the expected account reference and then discarded. The
  database rule (no 12-digit account ID in rows) applies.

## 4. Verifying Terraform address to AWS identity

The adapter runs one verification per (project, target, stack, Terraform address). Every step must pass for a
`managed` or `deployed` verdict. A step that fails stops the verification and returns the mapped status (section 6).

### 4.1 Inputs that come from the platform (not from the state)

- `project`, `target` and `stack` (the stack row, with its `state_key_ref` name, from GAP-4 uniqueness).
- The Terraform address from the verified source: the resource block exists in the stack's source at the source revision
  (40-hex) and `source_status = ok`. The address is `module path + type + name + index key`.
- The target's expected account reference (opaque) and region. Both come from the target row, not from the state.
- The discovery run that last observed the item (status and time), for the D4-5 evidence rule.

### 4.2 Procedure

1. **Source identity.** Confirm the DEF-10 source identity: `source_status = ok`, stack and address present. If not,
   stop with `unknown` (source unavailable) or `not_verified` (source identity incomplete).
2. **State read.** Read the state object by `state_key_ref` through the broker (section 7). The read must succeed within
   the time and size limits (PENDING P7). A missing, unreadable or oversize object stops with `unknown`.
3. **Format and freshness.** Refuse an unsupported `format_version`. Compare `serial` with the last verified serial for
   the stack (PENDING P6). A serial that goes backwards or a changed lineage stops with `not_verified`.
4. **Address match.** Find the managed resource instances with the exact module path, type, name and index key. Exactly
   one match is needed. Zero matches means the address is not in state (`not_verified`, section 6). Two or more matches
   are ambiguous (`not_verified`).
5. **Identifier.** Read the allowlisted identifier attribute for that type. If it is missing or empty, `not_verified`.
6. **Account and region check.** Parse the `arn` in memory. The account part must equal the target's expected account
   reference, and the region part must equal the target region. A mismatch stops with `not_verified`, reason
   `account_mismatch` or `region_mismatch`, and the account value is not shown. If the type has no ARN, the account and
   region come from the AWS read in step 7 only.
6a. **Type check.** The ARN service and resource type must match the allowlisted type. A mismatch is `not_verified`.
7. **AWS confirmation.** Call a read-only describe operation for that identifier in the target account and region,
   using an operation already on the Stage D allowlist. Outcomes:
   - Found: the identity is verified (address, state identifier, AWS identifier, account, region all agree).
   - Not found and the scan of that type for that target and region succeeded: the item is absent in AWS.
   - Not found and the scan failed, was partial or timed out: `unknown`.
   - Call error or throttling: `unknown` (never a deployed or not-deployed claim).
8. **Discovery agreement.** The inventory row for the same identifier must be the one the discovery run found. If the
   discovery row is missing, or another row claims the same identifier, `not_verified` (ambiguity rule, D4-7).
9. **Cross-state uniqueness.** The same AWS identifier must not be claimed by two addresses in the same project and
   target (across the stacks read). Two claims give `not_verified` for both.

The verification never calls `terraform` (no `state pull`, `show`, `plan`, `apply` or `init`). It never writes a file.

## 5. Where it runs and what it may keep

### 5.1 Runs in

- A **trusted worker**: a process inside the backend trust boundary, with the broker and the read role. It is not the
  web server, not an API route reachable by the browser, not the MCP server, and not part of the Cursor workspace.
- The worker is triggered on demand by the Stage G plan or import flow, or on a schedule (PENDING P8). Its code path
  is separate from the Stage D discovery code path.

### 5.2 Never runs in or is reachable from

- **The AI agent.** No MCP tool, no Cursor rule that calls it, no tool argument that accepts a state path, key or
  identifier from the agent. The Cursor Agent receives at most the DEF-10-gated inventory status, never a state-derived
  field.
- The browser. No route returns state-derived data. The inventory read path returns only the gated status and reason.
- The clone or workspace folder of a request. The worker never writes to a workspace.

### 5.3 What is kept

- In memory, for one run only: the allowlisted fields, a fingerprint of the state bytes (SHA-256, used only inside the
  run to detect a changed object, never logged or audited), and the parsed addresses. Freed at the end of the run.
- Never in PostgreSQL, in ordinary application storage, in audit `detail`, in SSE events, in logs, in error bodies, in
  temporary files or in the workspace.
- The output is a **verdict** only: the status values, the reason code, the time of the check and the counts of
  addresses checked. No identifier, ARN, address, account or region value is in the verdict.

### 5.4 Persisting the verdict

Where the verdict is kept is PENDING (P1). Both options keep the rule above that metadata never reaches the database:
- Option A: the verdict is computed for each read and cached in the worker for a short time (TTL, PENDING P8).
- Option B: the verdict (status and reason only) is stored in new status columns on the inventory row, written in one
  transaction with an audit event.

The DEF-10 gate runs on every read path in both options (section 7).

## 6. Verdicts and fail-closed statuses

### 6.1 Vocabulary

The adapter uses the existing status values of the three Stage D fields (D4-3). It adds no new status name.

| Field | Values the adapter may produce |
|---|---|
| `deployment_status` | `deployed`, `not_deployed`, `unknown`, `not_verified` |
| `ownership_status` | `managed`, `unmanaged`, `unknown`, `not_verified` |

Two fail-closed statuses carry the meaning of the decision:
- **Unknown**: the adapter cannot tell because an input is unavailable. Examples: the source is partial or failed, the
  state object cannot be read, the AWS scan failed or timed out, the adapter is not configured.
- **Not Verified**: an input is available, but the identity cannot be proven. Examples: the address is ambiguous, not in
  the state, mismatched in account, region or type, the state is stale, or only a name or tag matches.

A reason code (never shown as a status) explains each result. The reason codes are listed in 6.3.

### 6.2 Rules

1. **Default is not verified.** Any result the procedure does not explicitly allow is `not_verified` (or `unknown` for an
   unavailable input). The adapter never defaults to `managed` or `deployed`.
2. **Managed** needs all of: source identity (DEF-10), a state read that passed (step 2 and 3), exactly one address
   match, the identifier present, account and region and type matched, AWS found the identifier in a successful scan,
   and no cross-state claim.
3. **Deployed** needs the AWS identifier found in a successful scan for that type, target and region. It also needs
   the identity checks of steps 1 to 9 in section 4.2 to pass.
4. **Not deployed** needs all of D4-5: source `ok`; a succeeded AWS scan for that type, target and region; reliable
   identity for the declaration (stack and address plus the state-stored identifier); and the scan covering the same
   project, target, account and region. A missing AWS match after a succeeded scan, with the identity above, is
   `not_deployed`. A missing match with any gap is `not_verified`.
5. **Unmanaged** is returned only when every state of the target was read and none claims the identifier, and the source
   scan is complete (PENDING P10). Otherwise the ownership is `unknown` (source failed, D4-6) or `not_verified`.
6. **Disagreement** between state and AWS (state has the identifier, AWS scan succeeded and did not find it) gives
   `ownership_status = not_verified`. The deployment field may still be `not_deployed` under rule 4.
7. **No upgrade of an unavailable result.** A later successful read can change a result. The adapter never copies a
   previous verdict into a new run.

### 6.3 Reason codes and their status

| Reason code | Condition | Deployment | Ownership |
|---|---|---|---|
| `adapter_not_configured` | Feature or read role not enabled | unknown | unknown |
| `source_unavailable` | Source failed or partial (D4-6) | unknown | unknown |
| `source_identity_incomplete` | Stack or address missing from the verified source | not_verified | not_verified |
| `state_not_found` | No state object for the stack key | unknown | unknown |
| `state_unreadable` | Read error, permission error or timeout | unknown | unknown |
| `state_too_large` | Over the size limit. Refused, never truncated | unknown | unknown |
| `state_format_unsupported` | Unknown `format_version` | unknown | unknown |
| `state_stale` | Serial moves back or lineage changed | not_verified | not_verified |
| `address_not_in_state` | No managed instance for the address | not_verified | not_verified |
| `address_ambiguous` | Two or more instances match | not_verified | not_verified |
| `type_not_allowlisted` | Type not in section 3.3 | not_verified | not_verified |
| `identifier_missing` | Allowlisted identifier absent | not_verified | not_verified |
| `account_mismatch` | ARN account is not the expected account | not_verified | not_verified |
| `region_mismatch` | ARN region is not the target region | not_verified | not_verified |
| `type_mismatch` | ARN service or type differs from the allowlisted type | not_verified | not_verified |
| `aws_scan_failed` | Scan failed, partial or timed out | unknown | unknown |
| `aws_call_throttled` | Describe call throttled or failed | unknown | unknown |
| `aws_identifier_absent` | Scan succeeded, identifier absent | not_deployed (rule 4) or not_verified | not_verified |
| `identity_verified` | All steps of 4.2 passed | deployed or not_deployed | managed |
| `discovery_row_mismatch` | Discovery row missing or another row claims the identifier | not_verified | not_verified |
| `cross_state_claim` | Two addresses claim one identifier | not_verified | not_verified |
| `name_or_tag_only` | Only a name or tag matches (no state identity) | not_verified | not_verified |

### 6.4 Relationship to the DEF-10 gate

The DEF-10 gate (`api/app/domain/inventory_verification.py`) currently only lowers a status: it shows `deployed` or
`not_deployed` only for a succeeded run, and `managed` only for a Git-defined item with a stack and address. The adapter
needs to raise an item to `managed` or `deployed`, which the gate does not allow today. Changing the gate to accept an
adapter verdict is PENDING (P9). Until the owner decides, the adapter has no effect on any read path.

## 7. Credentials (references only)

- **Read role.** The adapter assumes the read role through the broker (secrets design M1). The row holds the role name
  (`read_role_ref`) and no ARN in the adapter's config. The external ID is a secret reference (`secret_reference_id`),
  never a value. Session length is one hour or less.
- **State location.** The state backend is referenced by name (`state_key_ref`, and a bucket reference name). No bucket
  name, key path with account data, or ARN is written in the design, the database or the logs.
- **Expected account.** The target's expected account reference (opaque) and its verification status come from the
  broker's account check (secrets design, decision 1). Verification needs the O-1 and O-4 owner decisions.
- **Broker checks.** Before each read, the broker checks that the project matches, the account is verified, the
  reference is `active`, and the purpose is on the allowlist (`state_metadata_read`, and the describe purpose). Status is
  read from the database on every call, without cache.
- **No static key.** M5 (static access key) is not used by the adapter. It is blocked for production by default.
- **Decryption.** If the state is encrypted with a KMS key, the decrypt permission is scoped to that key only (PENDING P4).
- **Read-only policy.** The role policy has only the state object read (`GetObject`) on the exact stack key, and the
  describe operations on the allowlist. A policy test rejects any write, delete, list-all or wildcard action.

## 8. Failure and safety rules

- Never truncate. A state over the size limit, or a list of addresses over the limit, is refused with `state_too_large`
  or a structured error. A display limit must say so; a validation input is never truncated.
- Timeouts and retries have a fixed limit. A timeout is `unknown`, not a retry loop that hides the result.
- No partial state is used. A read that ends early is `state_unreadable`.
- Errors are sanitized: an error code and a reason, never a raw provider message that could contain an identifier.
- The adapter is off by default. With it off, the Stage D behaviour and the DEF-10 gate are unchanged.
- The adapter never changes the request state, never creates an approval, and never starts a plan or apply. Stage G
  approval and apply controls stay separate (decision 8 and G-IMP-2).

## 9. Dependencies

- GAP-4 (`UNIQUE (project_id, state_key_ref)`), so that one state maps to one stack.
- GAP-5 (root metadata at discovery), if the source identity needs the root's provider metadata.
- Stage D discovery and the three status fields (D4-3), and the DEF-10 gate.
- The broker and the account verification of the secrets design (Stage D verify, Stage G reads).
- Stage G plan and import flow (G-IMP-3 and G-IMP-4) use the verdict as their ownership check.

## 10. Tests

All tests use synthetic fixtures and stubs. Fixture state files contain only fake identifiers (for example
`vpc-mock-01`) and an account placeholder, never a real state file, account ID or ARN. No real AWS, GitHub or Cursor call.
Database tests run on PostgreSQL in the worktree's own Compose project, with no published host port.

| ID | Test | Expected |
|---|---|---|
| T-H1-01 | Allowlist parser on a fixture with canary values in tags, `user_data`, outputs, sensitive attributes, provider config and backend config | No canary string appears in the verdict, the logs, the audit detail or the error body |
| T-H1-02 | `data` blocks, module paths and `count` and `for_each` index keys | Only `managed` instances match; index keys match exactly |
| T-H1-03 | Two instances match one address | `not_verified`, reason `address_ambiguous` |
| T-H1-04 | Address missing from state, source ok | `not_verified`, reason `address_not_in_state`; never `managed` |
| T-H1-05 | Account mismatch in ARN | `not_verified`, `account_mismatch`; the account value is not shown |
| T-H1-06 | Region mismatch and type mismatch | `not_verified`, `region_mismatch` and `type_mismatch` |
| T-H1-07 | State missing, unreadable, timeout | `unknown`, reasons `state_not_found`, `state_unreadable` |
| T-H1-08 | State over the size limit | `unknown`, `state_too_large`, structured error; no truncation |
| T-H1-09 | Serial moves back, or lineage changes | `not_verified`, `state_stale` |
| T-H1-10 | Source failed or partial | `unknown`, `source_unavailable`; ownership not raised |
| T-H1-11 | Identifier found in a succeeded scan, all steps pass | `deployed` and `managed` |
| T-H1-12 | Identifier absent in a succeeded scan, full identity | `not_deployed` (D4-5 met); ownership `not_verified` |
| T-H1-13 | Identifier absent with a failed or partial scan | `unknown`; never `not_deployed` |
| T-H1-14 | Discovery row missing, or another row claims the identifier | `not_verified`, `discovery_row_mismatch` |
| T-H1-15 | Two addresses claim one identifier | `not_verified` for both, `cross_state_claim` |
| T-H1-16 | Name or tag match only, no state (DEF-10 regression) | `not_verified`; never `managed` or `deployed` |
| T-H1-17 | Adapter not configured | `unknown` everywhere; Stage D behaviour unchanged (regression) |
| T-H1-18 | Agent boundary: the MCP tool list and every route | No tool or route returns state-derived data; agent token gets 403 or 404 |
| T-H1-19 | Persistence: database rows, audit detail and SSE after a run | Only status, reason and time; no identifier, address, ARN, account or region |
| T-H1-20 | No disk and no Terraform: a run creates no file in a workspace and starts no `terraform` process | Process and filesystem stubs show no call |
| T-H1-21 | Credentials: role and external ID are references only; M5 path absent; session length 1 hour or less | Config and code scan finds no key, ARN or account pattern |
| T-H1-22 | Read-only policy document | Only `GetObject` on the exact key and allowlisted describe actions; any write, delete, list-all or wildcard fails |
| T-H1-23 | Broker checks: unverified account, revoked reference, wrong purpose, wrong project | Refused before any read; the status is read from the database each call |
| T-H1-24 | Cross-project stack or inventory row | 404, not 403 |
| T-H1-25 | DEF-10 gate with an adapter verdict | Gate still applies on every read path; AWS-only items never `managed` |
| T-H1-26 | Limits: time and size caps | Fixed caps enforced; overrun is `unknown` |

Acceptance for Stage G: T-H1-01 to T-H1-26 pass on fixtures; a live sandbox test runs only after owner authorisation,
with a disposable stack in a non-production account, and records only the verdict.

## 11. Owner decisions (all PENDING)

| ID | Decision needed | Default proposed here |
|---|---|---|
| P1 | Where the verdict is kept: computed per read with a cache (A), or stored in status columns on the inventory row (B) | PENDING. Either option keeps metadata out of the database |
| P2 | How the worker sends the verdict to the API (internal call, or a status write) | PENDING |
| P3 | Which account holds the state backend, and whether the read uses the discovery read role (O-4) or a separate state-read role | PENDING, depends on O-1 and O-4 |
| P4 | KMS decrypt for an encrypted state: key scope and owner | PENDING |
| P5 | Resource types beyond the Stage D allowlist, and the identifier attribute of each | PENDING. First release: Stage D types only |
| P6 | Freshness: how the serial and lineage are checked, and the maximum state age for `not_deployed` evidence | PENDING |
| P7 | Size limit and time limit for a state read | PENDING (a value is needed before code) |
| P8 | Trigger (on demand, schedule) and the cache TTL of the verdict | PENDING |
| P9 | Whether the DEF-10 gate may accept an adapter verdict to raise `managed` or `deployed` (a change to the "only lowers" rule); needs a new decisions entry | PENDING |
| P10 | Whether `unmanaged` may be returned when the target has several states | PENDING. Default: not returned unless every state was read |
| P11 | Whether state-derived identifiers may be persisted. Default here: no | PENDING |
| P12 | Whether G-IMP-3 (ownership after import) uses this adapter as its only verification | PENDING, owner confirmation needed |

The owner should confirm P1, P3, P9 and P11 before any Stage G code starts, because they decide the storage and the gate.

## 12. Open items and limits

- This is a design. No test was run for it, because it adds no code.
- The decision text names the adapter without a schedule, a size limit or a storage choice. Those are P1 to P8.
- The DEF-10 gate and the Stage D status model are used as they are at the base commit. Any change to them is P9.
- The 29 Dec 2026 lock file rule (`.terraform.lock.hcl`) is not in this base commit. It does not change this design,
  which reads state and not provider lock files.
