# Infrastructure gap tasks (consolidated)

Owner: Project Manager / Senior Tech Lead. Inputs: the Infrastructure Platform Architect review (`docs/reviews/architect-review.md`, branch `review/architect-review` `4afd284`), the Enterprise Platform Benchmark (`docs/reviews/enterprise-platform-benchmark.md`, branch `review/enterprise-benchmark` `984c375`), and the phase files.

**Status values:** `open` (not started), `branch` (fixed or built on a branch, not merged), `merged` (on the closure branch), `verify` (the finding came from the review commit and must be checked on the current head before work starts), `decision` (needs an owner decision).

**Priority:** `essential` blocks a planned capability or breaks an approved security rule. `recommended` improves a stage before it depends on it. `optional` is a future enhancement.

## 1. Architect findings

| ID | Finding (short) | Priority | Status | Team | Phase | Dependencies | Acceptance (summary) |
|---|---|---|---|---|---|---|---|
| H1 | Declared Terraform resources never reach `deployed`, so direct modify is unreachable | essential | verify | Stabilization | D | D.7, D.10 | Modify of a verified deployed item works in the browser and API |
| H2 | No AWS account identity check (STS) before discovery or deployment | essential | branch (`5fb2017`, interface only) | Stage I | I, before G | O-1, O-4 | Verified identity gate runs before every discovery and plan |
| H3 | Lease token is model-visible; holder is self-declared | essential | open | Stage E | E | Decision 3 | Token never in model output or tool arguments; holder bound to session |
| H4 | Secret-shaped content saved before scan | essential | merged (`73d13b8`, `bac82fe`) | Stabilization | D | — | Regression tests pass on the closure head |
| H5 | One global Terraform source for every project | essential | branch (`4188d57`, resolver only) | Stage J | J, before multi-project | Schema decision on `repo_ref` | Each project reads only its own source; call sites wired |
| M1 | Restricted targets listed to any project member | essential | verify (fixed by `a2ffbc5`) | Stabilization | C | — | Restricted targets hidden from non-members on `GET /targets` |
| M2 | Live event stream reveals restricted-target activity | essential | verify (fixed by `a2ffbc5`) | Stabilization | C | — | SSE events filtered by target visibility |
| M3 | Secret detection too narrow (no `ASIA` keys) | recommended | open | Stage I | I | Shared secret-pattern constant | `ASIA` and other temporary keys refused |
| M4 | Account IDs and ARNs accepted in request configuration | essential | decision | Stage I | I | O-1 | Refused in configuration, or stored as restricted metadata by owner decision |
| M5 | Create requests do not check selector values against inventory or the target's account | recommended | open | Stabilization | D | D.6 | A value not in inventory is refused with a field error |
| M6 | Subnet form reads the mock registry, not discovered inventory | essential | verify | Stabilization | D | D.6 | Subnet form uses the discovered VPC selector |
| M7 | Cross-project duplicate account registration not detected | recommended | open | Stage J | J | — | Duplicate account reference refused across projects |
| M8 | Targets not checked against account environment; no target API | recommended | open | Stage K | K | GAP-1, GAP-3 | Target create checks environment; target API exists |
| M9 | Discovery lock process-wide and held across network calls | recommended | open | Stage I | I (SI-1) | — | Lock scoped per account; no network call under lock |
| M10 | Source scan has no size limit | recommended | open | Stage F | F (E.14, F.1) | — | Oversize source refused with a reason code |
| M11 | Declared resources shown as managed without verified ownership | essential | verify (DEF-10 merged) | Stabilization | D | DEF-10 | No label without verified identity; browser check passes |
| M12 | No authentication; every visitor is the local dev identity | essential before multi-user | open | Stage J | J (SSO) | Owner decision on identity provider | Real sign-in before any non-local use |
| L1 | Instance inventory has no VPC or subnet link | recommended | open | Stage G | G (impact view) | — | Impact view lists dependent instances |
| L2 | Config-only modify accepts `not_deployed` | recommended | decision | Stabilization | D | Decision 8 | Either removed, or owner confirms the wider rule |
| L3 | Discovery start needs `create_request` permission | optional | open | Stage I | I | RBAC design | Separate `run_discovery` permission |
| L4 | Denied requests for unknown projects store the raw slug | optional | open | Stage I | I | — | Raw input not logged |
| L5 | MCP project scope from an environment list; plain HTTP | essential | open | Stage E | E, with H3 | Architecture 17.6 | MCP principal checked against the projects table; HTTPS |
| L6 | Target grant can exceed the project role | decision | decision | Owner | — | — | Owner confirms the intent |
| L7 | Approval gate binds only request code and plan hash | essential before G | open | Stage G | G | Decision 3 | Gate binds code revision, target, account, state version and expiry |

## 2. Enterprise benchmark recommendations

| ID | Recommendation | Priority | Team | Phase | Note |
|---|---|---|---|---|---|
| E-1 | Each validation check recorded as advisory or blocking | recommended | Stage F | F.10 | Data in the check result |
| E-2 | Approval recorded with approver identity and plan hash, shown in the UI | essential for G | Stage G | G | Already planned |
| E-3 | Audit export (CSV or JSON) with filters | recommended | Stage I | I | No automatic deletion stays |
| E-4 | Requester can withdraw a Pending request | optional | Stabilization follow-up | after C | Owner decides |
| E-5 | Designated approver per target (UAT auto, SBE and production manual) | essential for G | Stage G | G | decisions.md Q3 |
| E-6 | Per-target status and last discovery run on the environment page | recommended | Stage D follow-up | after D | — |
| E-7 | Monitoring view for expired leases, lost sessions and retries | recommended | Stage E | E | — |
| E-8 | Connection test action (`POST /connections/{id}/test`) | recommended | Stage D follow-up | after D | Read-only |

**Not now (out of scope or later):** a second policy language beyond the planned static checks; cost estimation; a private module registry; nested spaces or organizations; custom RBAC roles; drift detection (Stage J or I, details unverified).

## 3. Rules

- A `verify` finding is checked on the current head before anyone works on it. Some may already be fixed by the security merges listed above.
- Each gap is assigned to one Phase Team Lead. The Project Manager makes the assignment.
- Findings are not implemented outside the owning team's branch.
- The two review agents update this file only when a meaningful change happens. They do not modify application code.
- Unverified enterprise claims (listed in the benchmark, section 9) are not used in product decisions.
