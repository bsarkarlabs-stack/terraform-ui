# Infrastructure Platform Architect review, 29 Dec 2026: re-check on the integration head

Status: review only. Written by the Infrastructure Platform Architect agent on branch `review/architect-review`.
Integration head checked: `int/project` at `6a67d56` (merge of migration chain 0006b, `5023b93`).
Companion files: `INFRASTRUCTURE_GAP_TASKS.md` (H, M and L rows updated in this commit), `docs/reviews/architect-review.md`
(the first review, based on `62656bc`). This note does not change the E rows, which belong to the benchmark analyst.

## 1. Method and limits

- Read the backlog, `docs/decisions.md` (including the owner direction of 29 Dec 2026 on architect findings and the
  centralized secrets proposal), `status.md`, the phase files and the platform-gap-review procedure.
- Checked every H, M and L row against the code on `6a67d56`. Each cited line was read on that head. Duplicates were
  checked before any ID was added.
- Changes between `47576fc` and `6a67d56` are migrations only (`0004e` to `0006`). They touch no H, M or L finding.
- No tests, builds, live AWS, GitHub or Cursor calls, Docker runs or Git operations on other branches were made.
  The rule that forbids reading `.env`, state, plans, `.terraform/` and real `*.tfvars` was kept.

## 2. Backlog changes

| Change | IDs | Notes |
|---|---|---|
| Closed on the head | H1, H4, M1, M2, M11 | With merge SHAs in the backlog. H1 and M11 rest on the DEF-10 gate (`4a4f07b`). H4 and M1/M2 rest on their merges. Tests and browser checks were not repeated here |
| New | H6 | No read-role resolver. Every live discovery ends `NotConfigured`. Essential before live AWS |
| Updated evidence or status | H2, H3, H5, M3, M4, M5, M6, M7, M8, M9, M10, L1, L2, L5, L6, L7 | Still open, branch or decision. Evidence now cites the head |
| Unchanged | M12, L3, L4 | Still open. Re-confirmed |

Totals: 5 closed, 1 new, 16 updated, 3 unchanged. The backlog has 25 H, M and L rows.

## 3. Essential findings that gate a stage

These are the only findings that can block a stage. Each has an owner and a next action in the backlog.

| ID | Gates | Why it is essential | Next action (owner team) |
|---|---|---|---|
| H2 | Stage I before G | No account identity check before discovery or plan. A run against the wrong account is stored under the target's label | Merge `5fb2017` after rebase onto `6a67d56`, wire it into `execute_run` before any collector call (Stage I) |
| H3 | Stage E | The MCP claim returns `lease_token` to the model (`mcp_server.py:200-210`). The holder is a free string | Return a token reference the model cannot reuse, bind the holder to the session (Stage E) |
| H5 | Stage J before multi-project | One `SBE_SOURCE_REPO` serves every project (`inventory.py:175`) | Merge `4188d57` after the `repo_ref` schema decision (Stage J) |
| H6 | Stage I pilot, before live AWS | Only `NotConfiguredRoleResolver` exists (`aws_discovery.py:174`). Live discovery cannot run | AssumeRole resolver with external ID, read-only allowlist, pilot account only (Stage I). Depends on O-4 |
| M4 | Stage I | Request configuration accepts 12-digit IDs and ARNs (`requests_db.py:95-102` checks secrets only) | Owner decision D1 (section 5) |
| M6 | Stabilization, Stage D | Subnet VPC choices and validation use the mock registry (`routers/subnets.py`). The form looks live but is not | Route VPC list and validation through inventory selectors (D.6 rule). Stabilization |
| L5 | Stage E | MCP scope comes from the `SBE_MCP_PROJECTS` environment list, not the projects table | Check the MCP principal against the projects table (Stage E, with H3) |
| L7 | Stage G | No approval record or gate exists on the head. Apply cannot bind code, target, account, state version and expiry | Build the gate in Stage G, per Decision 3 |
| M12 | Stage J, before any non-local use | Every visitor is the local dev identity (`auth/identity.py`) | Owner decision D5 (section 5), then SSO in Stage J |

Not essential for any current stage: M3, M5, M7, M8, M9, M10, L1, L3, L4, L2 and L6. Each waits for its phase.

## 4. Dashboard, operator workflow and security notes (head `6a67d56`)

The first review's capability table (C01 to C24, `docs/reviews/architect-review.md`) still holds, with these changes:

- **Targets and event stream (M1, M2):** the target list and the SSE stream now filter by target visibility
  (`projects_api.py:98-110`, `events_api.py:69, 86`). Closed.
- **Secrets in stored diffs (H4):** scanned before store and before return, and secret-named files are never staged
  (`2a3482c`, `aac32d9`). Closed.
- **Modify flow (H1, D.7):** a modify names an inventory item. A typed reference alone is refused before the API.
  Deployed items need an observing run, and `not_verified` is the default without one (`inventory.py:987-1000`).
  Closed on the code path. Live use waits for H6 and H2.
- **Create forms and selectors (M5):** the New Change form offers inventory selectors (D.6). The API create path does not
  check the values sent, so a direct API call can bypass the selectors.
- **Subnet form (M6):** the form calls the API (`web/lib/api/subnets.ts:28`), but the API returns registry VPCs. A new
  company project would see mock VPC IDs as real. The fix is a routing change, not a UI change.
  The VPC list is project-scoped, so this is a data-source defect, not a cross-project leak.
- **Connection status:** account and repository references are still written as `unverified`. There is no verify route
  (the only POST routes in `project_admin_api.py` create projects, members, accounts and repositories). The operator
  cannot tell whether a connection works. This is the benchmark's E-8 gap, and it needs no new ID.
- **Discovery start (L3):** the start route needs `create_request`, so a requester can start a discovery run.
- **Permissions:** the subnet routes need `read` and `create_request` (`routers/subnets.py:41, 69`). The inventory and
  selector routes need `read`, and discovery start needs `create_request`. The routes read in this note check target
  visibility (inventory, subnets, events). Other routes were not re-read.
- **Audit:** denied requests are audited with the requested slug (L4). Refused MCP calls are audited with the holder.

No new security finding beyond H6 was confirmed on the head. Items reviewed and not changed: the operation allowlist
and botocore hook in `aws_discovery.py`, the `refuse_account_id` rule for connection routes, and the append-only audit
table.

## 5. Owner decisions needed

Each question states the options and my recommendation. None is decided by this note.

- **D1 (M4): account IDs and ARNs in request configuration.** Options: (a) refuse 12-digit IDs and ARNs in request
  configuration everywhere; (b) store them as restricted configuration metadata, as owner direction item 5 allows.
  Recommendation: (a) for request configuration. Keep the expected account ID only in the provider file, masked (O-1).
- **D2 (L2): configuration-only modify with `not_deployed`.** Options: (a) keep, because owner rule S4 (`75b25f2`) makes
  verified source identity the gate and not deployment status; (b) remove `not_deployed` from
  `_CONFIG_ONLY_DEPLOYMENTS`. Recommendation: (a), with the owner confirming S4 explicitly.
- **D3 (L6): target grant above the project role.** Options: (a) a target role may not exceed the project role;
  (b) allow a higher target role for admins only. Recommendation: (a). No public grant route exists yet, so this blocks
  nothing today.
- **D4 (H2, H6): read role and identity check.** Options: (a) AssumeRole from a trusted identity with an external ID,
  read-only actions, expected account checked by STS (`decisions.md` O-4); (b) a static key. Recommendation: (a). Lock
  O-1 and O-4 before Stage I starts, because both H2 and H6 depend on them.
- **D5 (M12): identity for the first non-local use.** Options: (a) company SSO through OIDC; (b) local accounts managed
  by the platform. Recommendation: (a). Stage J waits on the owner's choice of provider.
- **D6 (H5): `repo_ref` schema.** Options: (a) a project-scoped repository connection id on each target; (b) keep a
  single global source. Recommendation: (a). This is a schema decision, so it needs owner approval before Stage J.

## 6. Not verified

- Tests and browser checks for H1, H4, M1, M2 and M11 were not run in this review. Each closure relies on the code and
  the merge log.
- `5fb2017` (H2) and `4188d57` (H5) were read from their branch commits, not run.
- Migrations `0004f` to `0004h` were checked only for the change list. Their content was not reviewed for H, M or L.
- Plain HTTP for MCP (L5) was confirmed only for the loopback origin list and the compose-internal API URL. Remote
  transport was not reviewed.
- botocore was not installed on this machine, so SDK behaviour is read from code only.
- The web proxy routes and the cookie and session handling in `web/` were not reviewed in depth for this note.
