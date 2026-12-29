# Owner gates register

Status: draft for owner review. Base: origin/main f87dc45. Nothing here is merged or pushed.
Rule: every open gate has an accountable owner, a steward, a default if nobody answers, and a deadline.
TL decisions are technical and reversible, and each one needs owner confirmation. Owner-needed rows list the exact question.

## 1. Roles, stewards and deadlines

| Code | Role | Holder | Decides |
|---|---|---|---|
| PO | Platform owner | bsarkarlabs (the user) | Business, policy, money, AWS account, repository names, outward actions, sign-offs |
| TL | Senior Tech Lead | coordinator session | Technical, reversible decisions where code or docs give a clear answer |
| SR | Security reviewer | PO until a reviewer is named | SEC items and security checks in trust, approval and secret designs |

Stewards (one per gate; the team lead whose phase needs the gate; prepares the question and options). Definitions exist on origin/main, but the agent types are not registered until the session reload (row RELOAD).

| Code | Steward | Definition |
|---|---|---|
| SL-E | Stage E lead | `.claude/agents/team-lead-stage-e.md` |
| SL-F | Stage F lead | `.claude/agents/team-lead-stage-f.md` |
| SL-G | Stage G lead | `.claude/agents/team-lead-stage-g.md` |
| SL-I | Stage I lead | `.claude/agents/team-lead-stage-i.md` |
| SL-J | Stage J lead | `.claude/agents/team-lead-stage-j.md` |
| SL-K | Stage K lead | `.claude/agents/team-lead-stage-k.md` |
| SL-S | Stabilization lead (C and D closure) | `.claude/agents/team-lead-stabilization.md` |

Deadlines (PROPOSED; the Project Manager sets final dates from estimates, decisions.md item 15). If there is no answer by the deadline, the default in the row applies.

| Code | Date | Applies to |
|---|---|---|
| DL-A | 2027-01-15 | Blocks work running now (Stage E, C and D closure, H2, Stage K start) |
| DL-B | 2027-02-28 | Before Stage G starts |
| DL-C | 2027-04-30 | Before Stage I, J or K real use |
| DL-D | 2027-06-30 | Before M6 or any SBE or production work |

## 2. Counts

- DECIDED-BY-TL: 38 (owner to confirm each)
- READY-FOR-TL: 1
- OWNER-NEEDED: 45
- Total gates: 84

SEC-G1 to SEC-G3 are covered by P-20. S2 is P-2. Q-D is P-15. S3 is I-1 to I-3. O-1 to O-7 and secret rules 1 to 5 are OD-10. D2 is Q3. Stage E accepted-benchmark items E-2 to E-10, E-12 to E-18 and E-20 are accepted by owner item 17 and are not gates.

## 3. Register

### 3.1 Stage G (stage-g-plan.md section 8)

| Gate | Question | Type | Owner | Steward | Default if no answer | Blocks | Deadline | Status |
|---|---|---|---|---|---|---|---|---|
| P-1 | Which refs may assume the plan role, and how does the saved plan reach apply? | technical | TL (SR checks) | SL-G | Option a: plan-only role; apply from main using the saved plan by run ID | G3-2, G7-2 | DL-B | DECIDED-BY-TL: option a. Only option that keeps the recorded "apply trusts main only" and "apply the exact reviewed plan" (decisions.md). Plan role gets no apply rights. SR checks trust text in G12-2. |
| P-2 | Name of the automation repository (apply workflow, main only), and its GitHub owner | data | PO | SL-G | Private repo `sbe-terraform-automation` under the owner's GitHub account | G1-1, G3-1, G7-1 | DL-B | OWNER-NEEDED: Use `sbe-terraform-automation` under your account (A), or name another repo and owner (B)? |
| P-3 | Who may approve or reject? Can a requester approve own request? Who approves destroy or replace? | policy | PO | SL-G | No self-approval; project admin approves; destroy or replace needs a second admin | G2-2, G11-1 | DL-B | OWNER-NEEDED: A) project admin only, no self-approval, second admin for destroy or replace; B) project admin plus auditor. |
| P-4 | Approval expiry window, in hours? | policy | PO | SL-G | 24 h | G2-3 | DL-B | OWNER-NEEDED: A) 24 h; B) 72 h. |
| P-5 | Which stacks and targets may auto-apply in UAT, and who maintains the policy file? | policy | PO | SL-G | Deny all: no auto-apply | G1-1 | DL-B | OWNER-NEEDED: A) list stacks and maintainer now; B) keep deny-all until a list is sent. |
| P-6 | What is an "unexpected" replacement, and may a replace be pre-approved in the policy? | policy | TL (PO confirms) | SL-G | Any replace needs approval; none pre-approved | G11-1 | DL-B | DECIDED-BY-TL: any replace needs explicit approval, none pre-approved. Reason: decisions.md "Owner confirmation" item 2 and section 8.2 say destroy and replace need approval even in UAT. |
| P-7 | Write-once approvals: application rule only, or database rule too? | technical | TL | SL-G | Both | G2-1 | DL-B | DECIDED-BY-TL: both. Application rule plus database grant removing UPDATE and DELETE on approvals from `sbe_app`. Reason: audit rows are never deleted (F-5); `sbe_app` is already limited. |
| P-8 | Plan file retention; is plan JSON stored in the portal, or only counts? | policy | PO | SL-G | Counts and summary in portal; saved plan file kept 90 days; no plan JSON in portal or logs | G3-5 | DL-B | OWNER-NEEDED: A) the default above; B) keep plan files for the life of the request. |
| P-9 | GitHub environment claim for OIDC (GitHub Free has no environment reviewers)? | technical | TL | SL-G | No environment claim; exact repo and ref claims | G3-2, G12-2 | DL-B | DECIDED-BY-TL: no environment claim. Reason: Free plan has no environment reviewers, and Q4 keeps approval in the portal; exact `sub` claims still restrict role use. |
| P-10 | Affected-dependents method: plan graph only, or plan graph plus Stage D inventory? | technical | TL | SL-G | Plan graph; the screen states the method | G4-1 | DL-B | DECIDED-BY-TL: plan graph now; add inventory links after L1 (VPC link) exists. Reason: plan JSON is the only verified data at G4, and risk 4 requires the method to be shown. |
| P-11 | Post-apply verification beyond the subnet (EC2, EKS, security group)? | technical | TL | SL-G | Subnet only, for the UAT pilot | G8-1 | DL-B | DECIDED-BY-TL: subnet only for the pilot; each new resource type gets its own check and test. Reason: G8 pilot scope is the subnet. |
| P-12 | GitHub connection: GitHub App or fine-grained token? Pilot key store? | technical | TL | SL-G | GitHub App; pilot key in a Compose file secret | G12-1 | DL-B | DECIDED-BY-TL: GitHub App (works on Free, 1-hour tokens) and a Compose file secret for the pilot. Reason: O-5 and O-7 recommendations in secrets design. App registration is an outward action under P-15. |
| P-13 | Stage G migration number and name, and is an event-type migration needed? | technical | TL | SL-G | `0011_stage_g_approval`; `0011a_stage_g_event_type` only if the event CHECK list changes | G2-1, G10-1 | DL-B | DECIDED-BY-TL: `0011_stage_g_approval` on top of Stage F's `0010`. Event revision as `0011a` if needed, as with `0004a`. Reason: one revision per stage; `0007` and `0008` are taken by existing revisions and `0009` is the membership DELETE grant. |
| P-14 | Terraform CLI pin for plan and apply, and the version that supports configuration-driven import? | technical | TL (PO confirms) | SL-G | 1.9.8 | G3-3, G5 | DL-B | DECIDED-BY-TL: 1.9.8. Reason: already used for fixture checks (status.md); import blocks need 1.5 or later. |
| P-15 | Activate GitHub push of request commits to the source repo, and set commit identity (Q-D)? | outward | PO | SL-G | Stays inactive; no push | DEP-F4, G3-1 | DL-B | OWNER-NEEDED: A) activate, commits as the GitHub App identity (after P-12); B) keep inactive until you give written OK for each push. |
| P-16 | Which read-only AWS role reads state metadata, and which fields are sanitized? | data | PO | SL-G | Adapter not built; G6 blocked | G6-1 | DL-B | OWNER-NEEDED: A) reuse the read role from O-4 (AssumeRole with external ID); B) a separate state-read role. TL drafts the field list. |
| P-17 | Enterprise secret store beyond the pilot? | policy | PO | SL-I | Same as OD-09 | G12-1 | DL-C | OWNER-NEEDED: same question as OD-09; one answer closes both. |
| P-18 | Two-person rule for replacing or revoking production credentials (O-6)? | policy | PO | SL-I | Two-person rule on | Later (M6) | DL-D | OWNER-NEEDED: A) two-person rule (recommended); B) single approver with audit record. |
| P-19 | Owner sign-off for the first AWS change, with date and UAT target? | outward | PO | SL-G | No AWS change | G14-1 | DL-B | OWNER-NEEDED: A) sign off now, date and UAT target recorded in decisions.md; B) sign off at the G14 gate. |
| P-20 | Review of SEC-G1 to SEC-G3 (GitHub App key, OIDC trust, no long-lived AWS keys)? | policy | SR (PO) | TL | Not accepted; G12 stays blocked | G12 | DL-B | OWNER-NEEDED: A) accept SEC-G1 to SEC-G3 as written; B) accept with named changes. |
| P-21 | UAT account alias and role names for verification (account ID stays in the provider file only) | data | PO | SL-G | Not set; no AWS call | G8-1, G14-1 | DL-B | OWNER-NEEDED: A) give alias and role name now; B) give at G14. |
| P-22 | Scope of any SBE or production target in Stage G? | policy | PO | SL-G | None; out of scope until M6 | Section 2 | DL-D | OWNER-NEEDED: A) none until M6 (current position); B) name a target now. |

### 3.2 Stage I (stage-i-plan.md section 9)

| Gate | Question | Type | Owner | Steward | Default if no answer | Blocks | Deadline | Status |
|---|---|---|---|---|---|---|---|---|
| OD-01 | Managed PostgreSQL: which provider, and in Stage I or Stage J? | outward | PO | SL-I | Stage J (architecture 17.13); local Docker until then | SI-2, SI-3, SI-4 | DL-C | OWNER-NEEDED: A) provider named, in Stage I (leader brief); B) provider named, in Stage J (architecture 17.13)? |
| OD-02 | Where do API, web and database run in production, and how are they provisioned? | outward | PO | SL-I | Not chosen; pilot stays on local Docker | SI-2, SI-4, SI-6 | DL-C | OWNER-NEEDED: A) AWS, in the platform account; B) company-managed hosts. |
| OD-03 | Multi-process mechanism: per-request advisory lock, or store-owned fencing? | technical | TL | SL-I | Advisory lock | SI-1.2 | DL-C | DECIDED-BY-TL: per-request PostgreSQL advisory lock in the claim transaction (F.10-3 pattern). Reason: no new service; decisions.md lists it first; fencing needs a clone-folder redesign. |
| OD-04 | Production API worker count; does the Dockerfile default change from 1? | technical | TL | SL-I | One worker per container; scale by containers | SI-1.5 | DL-C | DECIDED-BY-TL: keep `--workers 1`; change only after SI-1 two-process tests pass. Reason: the in-process lock and clone logic assume one process (decisions.md). |
| OD-05 | Audit retention period for production; may any row be removed? | policy | PO | SL-I | Keep everything; nothing deleted | SI-5.1, SI-5.2, E-3 | DL-C | OWNER-NEEDED: A) keep all rows indefinitely; B) set a period, and archive before any removal. |
| OD-06 | Production audit access: keep admin and auditor roles, or map SSO groups? | policy | TL | SL-I | Pilot roles | SI-5.3 | DL-C | DECIDED-BY-TL: keep admin and auditor roles; SSO group mapping happens in J.1. Reason: recorded audit access rule (decisions.md, Stage B). |
| OD-07 | TLS termination point and certificate source? | outward | PO | SL-I | Terminate at platform ingress outside the app; no new service | SI-4.2 | DL-C | OWNER-NEEDED: A) cloud load balancer with managed certificate; B) company ingress with company CA. |
| OD-08 | KMS key owner, rotation period, and company TLS or encryption rules? | policy | PO | SL-I | Platform-account key, annual rotation | SI-4.3, SI-4.4, J.4 | DL-C | OWNER-NEEDED: A) platform-account KMS key, annual rotation; B) company-owned key under company rotation rule. |
| OD-09 | Enterprise secret store: AWS Secrets Manager with KMS, or company vault? | policy | PO | SL-I | AWS Secrets Manager with KMS if the platform runs in AWS, else company vault | SI-6.1 | DL-C | OWNER-NEEDED: A) AWS Secrets Manager with KMS; B) company vault. |
| OD-10 | Accept the secrets design recommendations O-1 to O-7 and secret rules 1 to 5? | policy | PO | SL-I | Recommendations apply to pilot only; production values wait | SI-6.1, SI-6.3, SI-6.5, H2 (O-1, O-4) | DL-A | OWNER-NEEDED: A) accept all as recommended; B) accept with named changes. Account ID placement is already set by D1 (decisions.md item 16). |
| OD-11 | Row-Level Security for production: yes or no? | technical | TL | SL-I | No RLS | SI-10.3 | DL-C | DECIDED-BY-TL: no RLS; application checks and composite foreign keys. Reason: recorded Stage B choice; owner asked for simplicity; can be added later. |
| OD-12 | Backup RPO and RTO for production? | policy | PO | SL-I | No target; drill records measured times only, no pass or fail | SI-2.5, T-SI-06 | DL-C | OWNER-NEEDED: A) give RPO and RTO numbers; B) defer; drill reports measurements only. |
| OD-13 | SSE max hold time; keep 120 s heartbeat and 15 min lease? | technical | TL | SL-I | Keep 120 s and 15 min; hold cap set after SI-10.1 measurement | SI-10.1 | DL-C | DECIDED-BY-TL: keep 120 s and 15 min (database design). Reason: the hold cap needs measured transaction lengths, which do not exist yet. |
| OD-14 | Python lock tool: pip-tools or uv? | technical | TL | SL-I | pip-tools (`requirements.lock`) | SI-9.1 | DL-C | DECIDED-BY-TL: pip-tools. Reason: keeps `api/requirements.txt` as input and the Dockerfile install path; adds no runtime tool. Either tool works (python-backend skill). |
| OD-15 | Terraform and AWS provider versions to pin for production? | technical | TL (PO confirms) | SL-I | Keep Terraform 1.9.8 and provider 5.100.0 | SI-9.2, SI-9.4 | DL-C | DECIDED-BY-TL: keep current pins. Reason: both already used and checked (status.md; decisions.md O-2). |
| OD-16 | CSP details, and image registry and tag policy? | technical | TL (PO reviews CSP) | SL-I | TL drafts; official images pinned by digest | SI-8.1, SI-8.2 | DL-C | DECIDED-BY-TL: TL drafts CSP in SI-8; official images pinned by digest and checked by script. Reason: SI-8.2 design; digest script already exists on `stage-i/si82-digest-pins`. |
| OD-17 | Confirm no Redis, Kafka, queue, search service or second AI provider in Stage I? | policy | TL | SL-I | No addition | SI-11.3 | DL-C | DECIDED-BY-TL: none added. Reason: decisions.md keeps no extra service or worker; any addition needs a new owner entry. |
| OD-18 | Is company SSO required before any production use, or after? | policy | PO | SL-I | Production waits for SSO | SI-5.3, SI-11 | DL-C | OWNER-NEEDED: A) SSO before production; B) production before SSO, with named compensating controls. |
| OD-19 | Rotation period for shared `SBE_MCP_TOKEN`; agent session length? | policy | PO | SL-I | 12 h sessions; token rotated every 90 days | SI-11.2 | DL-C | OWNER-NEEDED: A) rotate every 90 days; B) other interval (name it). Session length stays 12 h. |
| OD-20 | May SI-1 start before Stage E closes? | technical | TL | SL-I | No: SI-1 waits for Stage E claim and sweep code | SI-1 start | DL-C | DECIDED-BY-TL: no. Reason: SI-1 changes the same claim and sweep paths Stage E uses (OD-20 default; decisions.md "no parallel change"). |

### 3.3 Stage J (stage-j-plan.md section 5)

| Gate | Question | Type | Owner | Steward | Default if no answer | Blocks | Deadline | Status |
|---|---|---|---|---|---|---|---|---|
| Q1 | Is Stage J the row J list (J.1 to J.7), or narrower or broader? | policy | PO | SL-J | J.1 to J.7 as proposed; none scheduled | Stage J scope | DL-C | OWNER-NEEDED: A) row J as proposed; B) narrower (security items only). |
| Q2 | Does SEC-J1 SSO cover admin roles only, or also members and agent identity? | policy | PO | SL-J | Admin roles only (J.1) | J.1, J.5 | DL-C | OWNER-NEEDED: A) admin roles only; B) admin roles plus members. |
| Q3 | Does the company have an OIDC identity provider? If not, is option B with offboarding the path? (also M12, D2) | data | PO | SL-J | No non-local use; pilot keeps local identity | J.1, J.2, M12, D2 | DL-C | OWNER-NEEDED: A) yes: company OIDC, owner registers the app; B) no: auth.md option B with offboarding rule. |
| Q4 | Managed PostgreSQL hosting, and who owns the encryption key and rotation (SEC-J2)? | outward | PO | SL-J | Not chosen; local Docker | J.3, J.4 | DL-C | OWNER-NEEDED: same question as OD-01 and OD-08; one answer closes all three. |
| Q5 | J.5 agent identity: in J, or moved to E or I? (changes a security control; needs a decision entry) | policy | PO (SR reviews) | SL-J | Stays in J; Stage E keeps session-bound auth (H3) | J.5 | DL-C | OWNER-NEEDED: A) keep in J; B) move to E or I. |
| Q6 | Is Cursor background execution (J.6) in J at all, given the Cursor plan and source approval (I-3)? | policy | PO | SL-J | Not scheduled (stays L-1) | J.6 | DL-C | OWNER-NEEDED: A) keep in J; B) leave in 08-later. |
| Q7 | Is client onboarding (J.7) part of J, or its own stage? | policy | PO | SL-J | Part of J, unscheduled | J.7 | DL-C | OWNER-NEEDED: A) own stage; B) part of J. |
| Q8 | Where do drift detection (L-4), destroy workflow (L-5) and EKS stacks (L-6) belong: I, J or later? | policy | PO | TL | Stay in 08-later | L-4, L-5, L-6, E-18 | DL-C | OWNER-NEEDED: A) I or J (benchmark E-18 suggests drift at I or J); B) later. |
| Q9 | Boundary between Stage I (rotation, RLS) and Stage J (encryption review)? | technical | TL | SL-I, SL-J | I owns the rules; J runs the managed-DB encryption review | J.4, SI-4.3 | DL-C | DECIDED-BY-TL: I sets rules (OD-08, OD-11); J executes the managed-DB review (J.4). Reason: one owner per rule; matches SI-4.3 and J.4 text. |
| Q10 | Order: is J after H only, and may J start before the Stage I gate closes? | technical | TL | SL-J | J may run in parallel; no real use before H is accepted and the I gate passes | J start | DL-B | DECIDED-BY-TL: J may run in parallel. Reason: decisions.md item 10 (owner, 29 Dec): development continues in parallel. Stage J plan says "after H"; the item 10 direction is newer. Real use still waits for H and the I gate. |

### 3.4 Stage K (02k-stage-k-onboarding.md; TEAMS.md section 3)

| Gate | Question | Type | Owner | Steward | Default if no answer | Blocks | Deadline | Status |
|---|---|---|---|---|---|---|---|---|
| K-3 | Who builds the target and stack API? | technical | TL | SL-K | New developer, stage-k-03 | K-3 | DL-A | DECIDED-BY-TL: assign to a new developer under SL-K, after GAP migrations are on int/project. Reason: Stage K is owner-approved (decisions item 14); assignment needs no owner fact. |
| K-4 | Who builds the environment and stack forms UI? | technical | TL | SL-K | New developer, stage-k-04 | K-4 | DL-A | DECIDED-BY-TL: assign to stage-k-04 once the K-3 contract exists. Reason: as K-3. |
| K-5 | Who writes the onboarding security tests? | technical | TL | SL-K | New developer, stage-k-05 (SR reviews the test list) | K-5 | DL-A | DECIDED-BY-TL: assign to stage-k-05; starts after K-3 and K-4 exist, since the tests need the endpoints. |
| K-R | Stage K creation rules: admin-only project creation and member add? Member list visible to all members? | policy | PO | SL-K | Admin-only creation and member add; creator becomes admin | K-3, K-4, C2-3, C7-2 | DL-A | OWNER-NEEDED: A) admin-only creation and member add (current provisional rule); B) any signed-in user creates a project, and the project admin adds members. |

### 3.5 Stage E, F, C and D, security, auditor and team items

| Gate | Question | Type | Owner | Steward | Default if no answer | Blocks | Deadline | Status |
|---|---|---|---|---|---|---|---|---|
| E23 | Cursor credential transport: option A (client header) or B (trusted local bridge)? | technical | TL | SL-E | B | E23, H3 | DL-A | DECIDED-BY-TL: B. Reason: decisions item 3 bars credentials from model-visible content; B meets it without a live Cursor test. |
| E23-A | Approve a local Cursor-to-API test for option A (log-only header change on a separate branch)? | outward | PO | SL-E | Not run; B proceeds | E23 option A | DL-A | OWNER-NEEDED: A) approve, in a named window; B) no test. |
| E11 | Real Cursor test: set up and window? | outward | PO | SL-E | Built, awaiting real test | E11, F5-3 | DL-A | OWNER-NEEDED: A) approve setup and window; B) defer until Stage E is accepted. |
| I-3 | Written data-sharing reconciliation: may company or client source go to the Cursor model? | policy | PO | SL-E | Sanitized sample source only | Stage E real tests, F, J.6 | DL-A | OWNER-NEEDED: A) sanitized sample only until written authorization; B) approve real source once the reconciliation text is signed. |
| DEC6 | Decision 6 ("keep deployment status") is cut off in decisions.md | policy | PO | TL | Decision 8 (S4) stands as written | D.7, G | DL-A | DECIDED-BY-TL: decision 8 already states the rule in full; the cut-off line is superseded. Owner confirms, or resends the line. |
| F10-2 | Validation retry limit: 5 or 3? | technical | TL | SL-F | 5 | F10-2, F10-4 | DL-A | DECIDED-BY-TL: 5, as setting `SBE_VALIDATION_MAX_ATTEMPTS`. Reason: written default in 02f; separate from the 3 coding attempts (decision 5). |
| F-MIG | Stage F migration name: `0010_stage_f_validation`? | technical | TL | SL-F | `0010_stage_f_validation` | Stage F schema; P-13 | DL-A | DECIDED-BY-TL: yes, owner-level provisional decision. Reason: next free number after `0008_db_composite_fks`; `0009` is the membership DELETE grant (`0009_membership_delete_grant`). decisions.md lines 108 to 110 still give 0005 and 0009 and must be corrected by a new entry. |
| E-GATE | Stage E before Stage C acceptance? (decisions.md line 143 vs item 19) | policy | TL (PO confirms) | SL-E | Item 19 governs | Stage E integration | DL-A | DECIDED-BY-TL: item 19 governs (later owner direction). Reason: explicit and newer. Security gates H3 and L5 still apply before real Cursor use. Line 143 is corrected. |
| HCP-MCP | Approve the HashiCorp MCP image 1.2.0 for use? | outward | PO | SL-E | Use only after the E21-3 pin check | E21-3 | DL-A | DECIDED-BY-TL: approved by owner (decisions item 13, digest recorded). Reason: owner approval is recorded; real use still waits for E21-3. |
| C-ERR | Stage C API error shape (FastAPI `detail`) | technical | TL | SL-S | Keep `detail` | C web client | DL-A | DECIDED-BY-TL: keep. Reason: web maps status codes and no UI reads `detail`. Owner confirms at Stage C review. |
| S-8 | Owner acceptance of Stage C and Stage D (after QA PASS on the release candidate) | policy | PO | SL-S | Open; Stage D closure blocked; Stage E continues (item 19) | Stage D closure | DL-A | OWNER-NEEDED: A) accept once QA PASS on the release candidate; B) hold for named conditions. |
| M4 | Account IDs and ARNs in request configuration? | data | TL | SL-I | Refused in request configuration (D1) | M4, H2 | DL-A | DECIDED-BY-TL: refuse in request configuration; store only as restricted metadata in verified account configuration. Reason: decisions item 16 (D1) is owner-accepted; the checkpoint list is stale. The D1 fix branch still needs tests and review. |
| L2 | Config-only modify accepts `not_deployed`? | technical | TL | SL-S | Allowed under S4 | L2 | DL-A | DECIDED-BY-TL: keep allowed. Reason: decision 8 and item 16 (D2) are owner-accepted; the checkpoint list is stale. |
| L6 | Can a target grant exceed the project role? | policy | TL | SL-S | Capped at the project role | L6 | DL-A | DECIDED-BY-TL: capped at project role. Reason: item 16 (D3) is owner-accepted. Code at `auth/rbac.py:55-68` still returns the membership role, so a fix is needed. |
| M12 | Real sign-in before any non-local use (company SSO through OIDC) | data | PO | SL-J | No non-local use | M12, J.1 | DL-C | OWNER-NEEDED: principle accepted (item 16, D5); name the identity provider. Same question as Q3. |
| EPSILON | The "EPSILON items" named in CHECKPOINT-2026-12-29.md | policy | PO | TL | Line dropped from the checkpoint | Unknown | DL-A | OWNER-NEEDED: these items are not defined in origin/main, the backlog or the handover. A) name them and TL registers them; B) drop the line from the checkpoint. |
| SEC-NAMES | "SEC-1 to SEC-5" naming | technical | TL | SL-S | Keep H1 to H5 | Tracking | DL-A | DECIDED-BY-TL: keep H1 to H5. Reason: INFRASTRUCTURE_GAP_TASKS.md and decisions items 1 to 4 cite them; a rename breaks links. TEAMS.md section 8 item 1 is not on origin/main. |
| AUDIT-CAD | Progress auditor cadence: 2 or 4 minutes? | policy | PO (may lower later) | TL | 4 minutes | Monitoring | DL-A | DECIDED-BY-TL: 4 minutes. Reason: decisions items 7 and 8 (owner, 29 Dec). The two-minute text in ORCHESTRATION.md line 36 is stale and is corrected. |
| RELOAD | Restart Claude Code in the int-project worktree to register senior-developer-01 to 05 and the team-lead types? | outward | PO | TL | Stay in this session; senior and team-lead types unavailable | Team activation (SL-E to SL-K, senior developers) | DL-A | OWNER-NEEDED: only the owner can restart. A) restart now; B) restart after the current batch reports. |
| FSL | Adopt the Full-stack Lead model (replaces one phase lead per phase)? | policy | PO | TL | Keep one phase lead per phase (TEAMS.md) | Team activation | DL-B | OWNER-NEEDED: A) adopt the Full-stack Lead text (on branch docs/team-structure, not on origin/main); B) keep the current model. |
| NOTIFY | Notification channel for the approval queue (E-11)? | outward | PO | SL-G | Dashboard queue only; no outward notification | E-11 | DL-B | OWNER-NEEDED: A) email; B) chat channel. |
| E-19 | Runner for a private endpoint (EKS-dependent stacks)? | technical | PO (UAT endpoint) | SL-G | GitHub-hosted runner; no self-hosted runner | E-19, L-6 | DL-C | OWNER-NEEDED: A) UAT endpoint is private, so self-hosted runner in the client network; B) endpoint is public, so hosted runner. |
| I-1 | Terraform source location: host and repository name? | data | PO | SL-E | Local sample source only | M0, D, F, Q-C | DL-B | OWNER-NEEDED: A) GitHub repo (give name); B) another host (give name). |
| I-2 | UAT account alias, region and VPC IDs (read-only)? | data | PO | SL-G | No AWS call | M0, D, G, H2 | DL-B | OWNER-NEEDED: A) provide now; B) provide at G14. Answer together with P-21. |
| Q-C | First commit of the SBE Terraform source? | outward | PO | SL-G | No commit; sample source stays local | D, F | DL-B | OWNER-NEEDED: A) approve first commit to the source repo; B) hold until P-15 is decided. |
| O-4c | Extra blocked prefixes beyond IAM and KMS (catalog) | technical | TL | SL-S | IAM and KMS only | D | DL-C | DECIDED-BY-TL: keep IAM and KMS; add more only with a test and a TL entry. Reason: current catalog policy; no owner fact needed. |
| O-5c | Exists-in-AWS check for the catalog | technical | TL | SL-S | Deferred | D, I | DL-B | DECIDED-BY-TL: stays deferred until I-2 exists; no AWS call. Reason: the check needs the UAT account. |
| HYG | Fast-forward local `main` to origin/main | technical | TL | none | Not done | Hygiene | DL-A | READY-FOR-TL: fast-forward only, no push, no branch deletion. TL can do this now. |

## 4. Corrections found while building the register (no decision needed)

1. `docs/decisions.md` lines 108 to 110 give Stage F as `0005` and `0009`; the decided number is `0010` (see F-MIG).
2. `docs/decisions.md` line 143 conflicts with item 19; item 19 governs (see E-GATE).
3. `.claude/tasks/ORCHESTRATION.md` line 36 says "two-minute cycle"; decisions items 7 and 8 say four minutes (see AUDIT-CAD).
4. `.claude/tasks/CHECKPOINT-2026-12-29.md` lists M4, L2 and L6 as open; decisions item 16 accepts D1, D2 and D3. The checkpoint is stale.
5. `docs/design/stage-j-plan.md` says "row J starts after H"; TEAMS.md and decisions item 10 allow parallel work (see Q10).
6. Stage G P-13's first proposal `0007_stage_g_approval` collided with Stage F's `0007_grants_hardening` (see P-13). Decided number: `0011_stage_g_approval`.
7. Source notes: TEAMS.md section 8 item 1, the Full-stack Lead text and the consolidated backlog are not on origin/main. They exist only on unmerged branches or in the primary checkout. Those lines are cited only where noted.

## Known drift (docs review, 29 Dec 2026)

Rows above are kept as the record they were when written. These notes say what is now different.

- **F-MIG (row at line 133) and item 1 above.** They say `0007_stage_f_validation` is decided and that `docs/decisions.md` line 108 says `0006`. Neither holds now. `docs/decisions.md` line 108 says `0005`, and lines 109 and 110 give the Stage F working name as `0009`. Owner-level, provisional decision: Stage F is `0010_stage_f_validation`; the membership DELETE grant is `0009_membership_delete_grant`. On this commit `0007` and `0008` are taken by `0007_grants_hardening` and `0008_db_composite_fks` in `api/migrations/versions/`. The decisions.md rows are not corrected here; they need a new entry. No file named `0006_stage_f_validation` is cited here.
- **P-13 and item 6 above.** They first proposed `0008_stage_g_approval` and `0007_stage_g_approval`. Both numbers are taken on this commit (see above). Owner-level, provisional decision: Stage G is `0011_stage_g_approval`; the event revision would be `0011a_stage_g_event_type` (derived from the `0004a` pattern, not in the owner list). P-13 is updated to match.
