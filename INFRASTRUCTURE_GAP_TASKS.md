# Infrastructure gap tasks (consolidated)

Owner: Project Manager / Senior Tech Lead. Inputs: the Infrastructure Platform Architect review (`docs/reviews/architect-review.md`, branch `review/architect-review` `4afd284`), the Enterprise Platform Benchmark (`docs/reviews/enterprise-platform-benchmark.md`, branch `review/enterprise-benchmark` `984c375`), and the phase files.

**Status values:** `open` (not started), `branch` (fixed or built on a branch, not merged), `merged` (on the closure branch), `verify` (the finding came from the review commit and must be checked on the current head before work starts), `decision` (needs an owner decision).

**Priority:** `essential` blocks a planned capability or breaks an approved security rule. `recommended` improves a stage before it depends on it. `optional` is a future enhancement.

## 1. Architect findings

| ID | Finding (short) | Priority | Status | Team | Phase | Dependencies | Acceptance (summary) |
|---|---|---|---|---|---|---|---|
| H1 | Declared Terraform resources never reach `deployed`, so direct modify is unreachable | essential | closed (`4a4f07b`: DEF-10 gate, `67261c8`; D.7 modify rules, `b01fa75`). Reconcile gives `deployed` after a succeeded scan (`discovery/reconcile.py:194, 228`). Live path still needs H2 and H6 | Stabilization | D | D.7, D.10 | Modify of a verified deployed item works in the browser and API (QA repeats the browser run) |
| H2 | No AWS account identity check (STS) before discovery or deployment | essential | branch (`5fb2017`, not on int; no `sts` operation in `aws_discovery.py` allowlist) | Stage I | I, before G | O-1, O-4 | Verified identity gate runs before every discovery and plan |
| H3 | Lease token is model-visible; holder is self-declared | essential | open (`mcp_server.py:200-210` returns `lease_token` to the caller; `request_queue.py:36` checks holder format only) | Stage E | E | Decision 3 | Token never in model output or tool arguments; holder bound to session |
| H4 | Secret-shaped content saved before scan | essential | closed (`2a3482c` scan before store, from `73d13b8`; `aac32d9` secret-named files, from `bac82fe`) | Stabilization | D | — | Regression tests pass on the closure head (test run not repeated in the 29 Dec re-check) |
| H5 | One global Terraform source for every project | essential | branch (`4188d57`, not on int; `inventory.py:175` still reads one `SBE_SOURCE_REPO`) | Stage J | J, before multi-project | Schema decision on `repo_ref` | Each project reads only its own source; call sites wired |
| H6 | No read-role resolver: `NotConfiguredRoleResolver` is the only one, so every live discovery ends `NotConfigured` (`aws_discovery.py:174, 204`; `inventory.py:156`) | essential before live AWS | open (new 29 Dec, architect re-check) | Stage I | I (pilot) | O-4 (AssumeRole, external ID), H2 | A read-only AssumeRole session from the approved read role; a live run in the pilot account only, after H2 |
| M1 | Restricted targets listed to any project member | essential | closed (`cc5545f` merge, contains `a2ffbc5`; `projects_api.py:98-110`) | Stabilization | C | — | Restricted targets hidden from non-members on `GET /targets` |
| M2 | Live event stream reveals restricted-target activity | essential | closed (`cc5545f` merge, contains `a2ffbc5`; `events_api.py:69, 86`) | Stabilization | C | — | SSE events filtered by target visibility |
| M3 | Secret detection too narrow (no `ASIA` keys) | recommended | open (only `AKIA` in `domain/secret_check.py:15` and `discovery/terraform_source.py:33`) | Stage I | I | Shared secret-pattern constant | `ASIA` and other temporary keys refused |
| M4 | Account IDs and ARNs accepted in request configuration | essential | decision (`services/requests_db.py:95-102` checks secrets only; `refuse_account_id` covers discovery config only) | Stage I | I | O-1; owner direction 29 Dec, item 5 | Refused in configuration, or stored as restricted metadata by owner decision |
| M5 | Create requests do not check selector values against inventory or the target's account | recommended | open (`requests_db.py` `create_request` checks only the resource type and configuration secrets for `create`) | Stabilization | D | D.6 | A value not in inventory is refused with a field error |
| M6 | Subnet form reads the mock registry, not discovered inventory | essential | open (the form now calls the API, but `routers/subnets.py:21, 37-56, 73` take VPCs from `registry.mock_data`) | Stabilization | D | D.6 | Subnet form uses the discovered VPC selector |
| M7 | Cross-project duplicate account registration not detected | recommended | open (only `uq_aws_accounts_project_label`, `db/schema.py:156`) | Stage J | J | — | Duplicate account reference refused across projects |
| M8 | Targets not checked against account environment; no target API | recommended | open (no target create route; `project_admin_api.py` has accounts and repositories only) | Stage K | K | GAP-1, GAP-3 | Target create checks environment; target API exists |
| M9 | Discovery lock process-wide and held across network calls | recommended | open (`inventory.py:66` `RUN_LOCK`; collector called inside `with RUN_LOCK` at `:306-318`) | Stage I | I (SI-1) | — | Lock scoped per account; no network call under lock |
| M10 | Source scan has no size limit | recommended | open (`discovery/terraform_source.py` has a module depth limit only, `:22, :300`) | Stage F | F (E.14, F.1) | — | Oversize source refused with a reason code |
| M11 | Declared resources shown as managed without verified ownership | essential | closed (`4a4f07b`: DEF-10 verified-identity gate `67261c8` on every read path; regression `e795c12`) | Stabilization | D | DEF-10 | No label without verified identity (browser check not repeated in the 29 Dec re-check) |
| M12 | No authentication; every visitor is the local dev identity | essential before multi-user | open (`auth/identity.py:5, 48`: `SBE_DEV_USER` local test login) | Stage J | J (SSO) | Owner decision on identity provider | Real sign-in before any non-local use |
| L1 | Instance inventory has no VPC or subnet link | recommended | open (`db/inventory.py:33`: no parent or VPC column on `inventory_items`) | Stage G | G (impact view) | — | Impact view lists dependent instances |
| L2 | Config-only modify accepts `not_deployed` | recommended | decision (`inventory.py:890`; owner rule S4 `75b25f2` makes source identity the gate) | Stabilization | D | Decision 8; S4 (`75b25f2`) | Either removed, or owner confirms the wider rule |
| L3 | Discovery start needs `create_request` permission | optional | open (`inventory_api.py:201`) | Stage I | I | RBAC design | Separate `run_discovery` permission |
| L4 | Denied requests for unknown projects store the raw slug | optional | open (`auth/rbac.py:5`: the denial is audited with the requested slug) | Stage I | I | — | Raw input not logged |
| L5 | MCP project scope from an environment list; plain HTTP | essential | open (`settings.py:36` reads `SBE_MCP_PROJECTS`; no projects-table check on the MCP principal) | Stage E | E, with H3 | Architecture 17.6 | MCP principal checked against the projects table; HTTPS |
| L6 | Target grant can exceed the project role | decision | decision (`auth/rbac.py:58-65` reads `target_memberships`; no public route grants them) | Owner | — | — | Owner confirms the intent |
| L7 | Approval gate binds only request code and plan hash | essential before G | open (no approval record or gate on int `6a67d56`) | Stage G | G | Decision 3 | Gate binds code revision, target, account, state version and expiry |

## 2. Enterprise benchmark recommendations

| ID | Recommendation | Priority | Team | Phase | Note |
|---|---|---|---|---|---|
| E-1 | Each validation check recorded as advisory or blocking | recommended | Stage F | F.10 | Open on 6a67d56 (no field). Vendor pattern: HCP policy and run-task levels; Spacelift plan policies warn or deny. Review 29 Dec |
| E-2 | Approval recorded with approver identity and plan hash, shown in the UI; plan review shows check results before approval | essential for G | Stage G | G | Open: `approve` permission unused on head. Atlantis does not bind approval to a plan. Review 29 Dec |
| E-3 | Audit export (CSV or JSON) with filters, and a retention statement | essential for I | Stage I | I | Upgraded from recommended (architecture 4.2 "Filter and export"). Open: no export on head. No automatic deletion stays. Vendor retention: HCP 14 days, Spacelift 30 days with webhook export. Review 29 Dec |
| E-4 | Requester can withdraw a Pending request (= earlier N3) | optional | Stabilization follow-up | after C | Open: no action or route on head. Owner decides (D-6). Review 29 Dec |
| E-5 | Designated approver per target (UAT auto, SBE and production manual) | essential for G | Stage G | G | decisions.md Q3. Open. Atlantis lets any commenter run apply (verified 29 Dec). Review 29 Dec |
| E-6 | Per-target status and last discovery run on the environment page (= N8) | recommended | Stage D follow-up | after D | Open: environments page has no discovery status on head. Review 29 Dec |
| E-7 | Monitoring view for expired leases, lost sessions and retries (= N9) | recommended | Stage E | E | Open: no operator view on head. Review 29 Dec |
| E-8 | Connection test action (`POST /connections/{id}/test`) (= N7) | recommended | Stage D follow-up | after D | Read-only. Open: no route on head; architecture 10.2 requires it. Review 29 Dec |
| E-9 | Paged lists with a next page: inventory, selectors and discovered catalog (= N1, N2) | recommended | Stage D follow-up | before GAP-6 | New. Open: `GET /inventory` has no limit or offset; discovered catalog capped at 100. Review 29 Dec |
| E-10 | Change-request list filters: origin, operation, date range (= N4) | optional | Stage C follow-up | after C | New. Open. Review 29 Dec |
| E-11 | Notifications for approval requests, failures and drift; channel chosen by owner (= N6) | recommended | Stage G | G | New. Open. Decision D-4. Review 29 Dec |
| E-12 | Module and variable view from Terraform source discovery (= N10) | optional | Stage D or E follow-up | after D | New. Open. Review 29 Dec |
| E-13 | Request detail shows the inventory item a modify changes (= N11) | recommended | Stage D.7 follow-up | after D.7 | New. Open: `request_inventory_refs` is in the API only. Review 29 Dec |
| E-14 | Cost-impact warning before approval (= N12) | optional | Stage G or later | G or later | New. Open. Needs an external estimator. Review 29 Dec |
| E-15 | Role reference page; confirmation step for member removal (= N13) | optional | Stage C follow-up | after C | New. Open. Review 29 Dec |
| E-16 | Platform admin settings page: global config, MCP token status, connection health (= N14) | optional | Stage I | I | New. Open: no page on head. Review 29 Dec |
| E-17 | Cross-project health for platform admins (= N15) | optional | Stage J | J | New. Open. Review 29 Dec |
| E-18 | Drift detection: scheduled read-only plan, report only; any remediation is a normal new request (extends L-4 in 08-later) | recommended | Stage I or J | I or J | New. Planned as L-4; not built. Vendors: HCP reports only; Spacelift reconciles only when enabled; env0 automatic or manual; Scalr no automatic. Review 29 Dec |
| E-19 | Execution path for a private endpoint: self-hosted runner in the client network for EKS-dependent stacks; no vendor runtime | essential for G (conditional: private endpoint only) | Stage G | G, L-6 | New. Open, not designed. Architecture line 390. Review 29 Dec |
| E-20 | State lock per stack; state version recorded at approval; recovery by a new reviewed request, no UI rollback | essential for G | Stage G | G, with L7 | New. Open: no state-lock code on head. Architect cross-review on mechanism. Review 29 Dec |

**Not now (out of scope or later):** a second policy language beyond the planned static checks; cost estimation; a private module registry; nested spaces or organizations; custom RBAC roles; drift detection (Stage J or I, details unverified).

## 3. Rules

- A `verify` finding is checked on the current head before anyone works on it. Some may already be fixed by the security merges listed above.
- Each gap is assigned to one Phase Team Lead. The Project Manager makes the assignment.
- Findings are not implemented outside the owning team's branch.
- The two review agents update this file only when a meaningful change happens. They do not modify application code.
- Unverified enterprise claims (listed in the benchmark, section 9) are not used in product decisions.
