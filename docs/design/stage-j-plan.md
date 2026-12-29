# Stage J: what the repository defines, proposed scope, and open owner questions

Status: **document only, no decision locked.** Branch `docs/stage-j-plan`, base commit `4a4f07b`
(`tl/d10-base-merge`). Written 29 Dec 2026 by developer-01 for the Tech Lead.

This file does not change `status.md`, any phase file under `.claude/tasks/`, or `docs/decisions.md`. Every item in the
proposed scope is marked **PROPOSED**. The whole scope is **PENDING OWNER CONFIRMATION**. Under the working-order rule in
`CLAUDE.md`, the owner reviews this document before any Stage J task is written into a phase file.

## 1. What the repository already says about Stage J

The repository does define Stage J, but only in outline. There is no Stage J phase file.

| Source (file, section) | What it says about J | Strength |
|---|---|---|
| `SBE_AI_Terraform_Platform_Architecture.md`, section 17.13, roadmap table, row "J (later)" | "Cursor background agent execution, new client onboarding, production identity provider (SSO), managed PostgreSQL with TLS and encryption at rest". Input: "Owner decisions". Phase file column points to `08-later.md`. | Defined scope, owner-approved roadmap (28 Dec 2026) |
| Same section 17.13, "Full sequence" and "Dependencies" | Sequence A to B to C to D to E to F to G to H to J. "J needs H." Gate I runs alongside B to H and blocks G and H. | Ordering only |
| `docs/decisions.md`, "Roadmap A to J and Stage F flow" (28 Dec 2026) | Repeats the full sequence A to J. Gate I is before any real AWS or GitHub use. | Owner decision (sequence only) |
| `docs/design/secrets-and-credentials.md`, section "Stage J" | SEC-J1 "Company SSO for admin roles (auth.md option A)". SEC-J2 "Review of encryption at rest and key rotation for the managed database". Table row: agent sessions move to "company SSO for agent identity (Stage J)". Database row: "Managed PostgreSQL with TLS and encryption at rest (Stage J)". | Proposed design, owner review pending (not locked) |
| `docs/design/auth.md`, section on options | Option A (company SSO, OIDC) is "best for real use (SBE, production)" and "before SBE or production use". Owner has not answered whether a company identity provider exists (question 1 in that file). | Proposed; owner input open |
| `docs/design/database.md` | "Managed PostgreSQL for future production." "TLS and encryption at rest for production only." Open: production TLS and encryption requirements from the company or client. | Proposed; owner input open |
| `.claude/tasks/08-later.md` | Items L-1 (Cursor background worker, phase 2), L-7 (future client onboarding), and others (L-2 to L-8). No item is labelled "Stage J". Header: "Not scheduled. Each item needs an owner decision before it starts." | Backlog, not scheduled |
| `.claude/tasks/README.md` | Lists `08-later.md` as "Not scheduled. Owner decides." No Stage J row. | Confirms not scheduled |
| `.claude/tasks/ORCHESTRATION.md`, roles | The leader owns "the Stage A to J roadmap". No task content. | Reference only |
| `status.md`, "Roadmap A to J" row | "Done (documentation only)", owner review. Lists the sequence A to B to C to D to E to F to G to H to J. | Documentation status |
| `.claude/agents/tech-lead.md`, `infrastructure-platform-architect.md` | Refer to the A to J roadmap and phase files A to K. No J content. | Reference only |

### Gaps and inconsistencies found

1. **No phase file for J.** Stages B to F have files `02b` to `02f`. Stage G has `04` to `06`, H has `07`, and I has
   "new phase file to be written before G starts" (not present). J points to `08-later.md`, which is a backlog list.
2. **No acceptance tests for J.** The rule "a stage is accepted only when its real tests pass" (section 17.13) cannot
   be applied to J until tests are written. The only J test-like items are SEC-J1 and SEC-J2, which are checklist
   lines without test IDs.
3. **Scope of J is mixed.** Row J mixes a product feature (background agent execution), an organisation feature (client
   onboarding), and security or infrastructure items (SSO, managed database). The secrets design puts SSO and managed
   database under J, while section 17.13 puts the same SSO item under J and the release-hardening work under I.
4. **Overlap with Stage I.** Stage I covers CSP, image digests, Python lock file, `/security-review`, token rotation,
   secret store and the RLS decision. Items such as secret rotation and the encryption review are close to J (SEC-J2).
   The boundary needs an owner decision.
5. **Items in 08-later.md not named in row J.** L-4 drift detection, L-5 destroy workflow, L-6 EKS-dependent stacks,
   L-2 Cursor extension panel and L-3 GitHub Team upgrade are not mentioned in J. Their stage is not defined.
6. **Architecture review findings are not saved.** `.claude/tasks/02h-architecture-gap-tasks.md` says the architect's
   written findings were not saved to the repository. None of the GAP items (GAP-1 to GAP-6) are labelled J. They are
   follow-up branches before Stage C/D closure, not Stage J. This document does not use the unsaved findings.

## 2. Proposed scope (PROPOSED, pending owner confirmation)

The scope below follows row J of section 17.13 and the Stage J items in the secrets design. Each task is an option
for the owner to accept, change or move. None is scheduled, and none is locked.

| ID | Task | Source in repo | Depends on | Owner input needed |
|---|---|---|---|---|
| J.1 | Company SSO (OIDC) for admin roles. The API validates the OIDC token and maps groups to the existing project roles. Fail closed when the identity provider is unreachable. No anonymous fallback outside `APP_ENV=local`. | 17.13 row J; SEC-J1; auth.md option A | Stage H accepted; company IdP and app registration | Does a company IdP exist? Who registers the app? Group-to-role mapping |
| J.2 | Offboarding rule and per-person identity mapping for the members list (fallback if no company IdP: auth.md option B). | auth.md options B and offboarding | J.1 decision | Is option B acceptable? Offboarding rule text |
| J.3 | Managed PostgreSQL for production with TLS (verified server certificate) and encryption at rest. Hosting choice recorded in a decision. Local Docker PostgreSQL stays the pilot default. | 17.13 row J; database.md; D15 in status.md | Stage H accepted | Hosting provider; company or client TLS and encryption requirements |
| J.4 | Review of encryption at rest and key rotation for the managed database, including the retention review of audit data before production. | SEC-J2; database.md "Retention review date before any production use" | J.3 | Key owner; retention period |
| J.5 | Agent identity: replace the shared MCP token with company SSO-backed agent identity, keeping project-scoped, expiring, revocable sessions (Stage E rules). | secrets-and-credentials.md, table "Cursor to platform" | J.1; Stage E accepted; decision 3 in decisions.md (29 Dec) | Owner decision on agent identity model. This changes a security control, so it needs a new decision entry |
| J.6 | Cursor background agent execution (phase 2): queue idempotency, retries, timeout and cancellation for background runs. | 17.13 row J; 08-later.md L-1 | Stage E and F accepted; Cursor plan and billing confirmed | Cursor plan; organisation approval to send source code to the model (I-3 in README) |
| J.7 | New client onboarding: separate source repo, automation repo, state, IAM role, credentials and audit namespace per client, with isolation tests across two clients. | 17.13 row J; 08-later.md L-7 | Stage G and H accepted; Stage I gate passed | Client list and contracts; per-client account policy |

### Not in the proposed scope (needs owner decision)

- L-4 drift detection, L-5 destroy workflow, L-6 EKS-dependent stacks, L-2 Cursor extension panel, L-3 GitHub Team
  upgrade: not named in row J. Proposed to stay in `08-later.md` until the owner places them.
- L-8 secret-value entry path: overlaps SEC-I2 (Stage I). Proposed to stay in Stage I.
- Stage I release hardening (CSP, image digests, Python lock file, `/security-review`, RLS decision, secret store):
  Stage I, not J. It is a gate before G and H.
- GAP-1 to GAP-6 (`02h`): follow-up branches before Stage C/D closure, not J.

## 3. Acceptance tests (PROPOSED)

The acceptance rule of section 17.13 applies. A test that needs an external system is reported as **built, awaiting
real test** until the owner sets up that system. No real IdP, managed database, Cursor or AWS call is made in
development. Test identities are test-only, and no authentication bypass is added to application code.

| ID | Test | Task | Real or simulated |
|---|---|---|---|
| T-J1-01 | A token from a stub issuer with the wrong audience or expired time is refused with 401. | J.1 | Simulated (stub issuer) |
| T-J1-02 | When the identity provider cannot be reached, every admin route returns a refusal. No anonymous access outside `APP_ENV=local`. | J.1 | Simulated |
| T-J1-03 | A group mapped to admin gives admin rights on the project; an unmapped group gets no role. | J.1 | Simulated, then real IdP |
| T-J1-04 | Project isolation is unchanged: a user from project A gets 404 on project B. | J.1 | Simulated and PostgreSQL |
| T-J2-01 | A removed member loses access on the next request (offboarding rule). | J.2 | PostgreSQL |
| T-J3-01 | The API refuses a managed database connection without TLS or with an unverified server certificate. | J.3 | Simulated; real managed instance awaiting owner setup |
| T-J3-02 | Migrations go up and down on a clean PostgreSQL instance with the runtime role (no DDL for `sbe_app`). | J.3 | PostgreSQL |
| T-J4-01 | Audit and log output contains no database credential or secret pattern (scan of sentinel values). | J.4 | PostgreSQL and log capture |
| T-J5-01 | An agent session from the company identity expires after its limit and is refused after revocation, on the next call. | J.5 | Simulated; real Cursor awaiting owner setup |
| T-J5-02 | No shared token appears in any tool argument or model-visible content. | J.5 | Simulated |
| T-J6-01 | A background run that is retried or cancelled twice produces one execution and one audit trail. | J.6 | Simulated executor |
| T-J6-02 | A background run that exceeds its timeout is stopped and marked failed, with the lease released. | J.6 | Simulated executor |
| T-J7-01 | Two clients share no state key, role, credential or audit namespace; a request from client A cannot read client B. | J.7 | Simulated (two stub clients) |
| T-J7-02 | A client onboarding run creates its separate repository, state and role references and refuses a duplicate client name. | J.7 | Simulated; real GitHub and AWS awaiting owner setup |

Quality gates for any J task follow `ORCHESTRATION.md` (ruff, mypy, npm lint and tests on touched files, secret scan).

## 4. Dependencies and gates

- Row J starts after H. J.1 to J.5 also need Stage E and F accepted (agent identity, J.5).
- Stage I is a gate before G and H, and runs alongside B to H. Items overlapping J (SEC-J2 rotation, RLS) are assigned
  to I or J by the owner.
- Company IdP, managed database hosting, Cursor plan and client list are owner inputs. Until they exist, the J tasks
  that need them stay "built, awaiting real test" or unstarted.

## 5. Owner must confirm the scope

No decision in this section is locked. Each question needs a written owner answer, recorded in `docs/decisions.md`
before a phase file is written.

1. Is Stage J the list in row J of section 17.13 (SSO, managed PostgreSQL, background agent execution, client
   onboarding), or should J be narrower (security items only) or broader?
2. Should SEC-J1 (company SSO for admin roles) cover only admin roles, or also members and agent identity (J.5)?
3. Does the company have an identity provider? If not, is option B with an offboarding rule the J.2 path?
4. Which managed PostgreSQL hosting is intended, and who owns the encryption key and rotation (SEC-J2)?
5. Is J.5 (replacing the shared MCP token with company-backed agent identity) in J, or does it move to Stage E or I?
   It changes a security control, so it needs a decision entry.
6. Is Cursor background agent execution (J.6) in J at all, given the open billing, plan and source-code approval
   inputs (I-3)?
7. Is client onboarding (J.7) a J task or its own stage, given that it needs separate repositories, state and roles?
8. Where do drift detection (L-4), the destroy workflow (L-5) and EKS stacks (L-6) belong: J, I, or later?
9. Where does the boundary sit between Stage I (secret rotation, RLS decision) and Stage J (encryption review)?
10. Confirm the order: J after H, and whether any J task may start before Stage I's gate is closed.

Until the owner answers, status stays: **Stage J is defined in outline only; the scope above is PENDING OWNER
CONFIRMATION.** No phase file, status row or decision is created for J by this document.

## 6. Sources read (read-only)

- `SBE_AI_Terraform_Platform_Architecture.md` section 17.13
- `docs/decisions.md` (roadmap and owner decision sections)
- `docs/design/secrets-and-credentials.md` (Stage I and J blocks, tables)
- `docs/design/auth.md`, `docs/design/database.md`
- `.claude/tasks/ORCHESTRATION.md`, `README.md`, `08-later.md`, `02h-architecture-gap-tasks.md`
- `status.md` (read only)
- Search for "Stage J", "J.", "J1" and roadmap wording across the repository (`.claude/`, `docs/`, root files)
