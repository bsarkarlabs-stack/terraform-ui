# Phase 02h: architecture-gap tasks (follow-up branches, not part of the Stage C/D closure branch)

Status: **planned, not yet merged.** Written 29 Dec 2026 on owner direction. Developers work on separate follow-up branches. Nothing here merges into `tl/d10-base-merge` or `main` until the Stage C/D closure is accepted and the owner authorises the merge.

Source: the architecture review by the infrastructure-platform-architect (29 Dec 2026). **Caveat:** the architect's written findings were reported in a subagent result and were not saved to the repository. This file records them as the Tech Lead read them. The owner should confirm the list and wording before any branch is merged.

## Rules

1. Base: `tl/d10-base-merge` at `0520e98` (contains all Stage C/D work and the secrets design). Each follow-up branch is separate and is not merged into the closure branch.
2. Keep the existing UI design and the existing FastAPI error format.
3. No secret values, no 12-digit account IDs in rows, no Terraform state read, no real AWS or GitHub call. Tests use fixtures and stubs.
4. Each developer runs its own Compose project name (for example `sbe-gap-dev02`). Do not use the `sbe-e2e` stack or ports 13000 and 18000. QA and the Tech Lead use those.
5. Targeted unit tests during implementation. Combined browser, E2E and integration acceptance runs after Stage C/D closure, together with Stage E.
6. Developers commit locally and report to the Tech Lead. They do not merge or push.
7. One senior developer (`senior-reliability-developer`) stays free for urgent Stage C/D defects. It takes no gap task.

## Tasks in scope

| ID | Task | Source | Owner |
|---|---|---|---|
| GAP-1 | Environment and stack creation API: admin `POST` for targets and stacks, with project scoping and unique names per project. A stack's source directory must exist in the verified source. | Architect: missing route | developer-02 (API) |
| GAP-2 | Environment and stack creation UI: forms on the existing Targets and Stacks area, with the empty, error and success states. | GAP-1 | developer-01 (web) |
| GAP-3 | AWS target management: a target is account + region + environment. Validate the role reference at insert (name format only; no ARN, no account ID). | Architect: `validate_role_ref` at insert | developer-02 (API), then developer-01 (UI) |
| GAP-4 | Stack state uniqueness: add `UNIQUE (project_id, state_key_ref)`, via a new Alembic revision. Never edit an applied revision. Check the current head first. | Architect: state key uniqueness | developer-02 |
| GAP-5 | Terraform root metadata at discovery: persist `required_version`, provider names and versions, and the presence (not the content) of the lock file. Source only. No state, no plan. | Architect: D.3 root metadata | developer-02 |
| GAP-6 | Discovery enhancements: key pairs (inventory) and instance types (reference catalog, per decisions.md, approved 29 Dec 2026), added to the EC2 allowlist explicitly with a test per operation. Both are read-only. The allowlist stays closed; nothing else is added. | Architect: missing discovery | developer-02 |

## Held back (not in this batch)

| Item | Why held |
|---|---|
| AWS account identity verify (STS `GetCallerIdentity`) | Depends on owner decisions on the expected account ID and the read role. See `docs/decisions.md` (secrets design, O-1 and O-4). Stage D verify waits for those. |
| Read-role mechanism | Owner decision O-4 in `docs/decisions.md`. |
| Import eligibility checks Terraform state (architect's D12-1 deviation) | Conflicts with S4: Stage D reads no Terraform state. Needs an owner decision before any change. |
| Secrets provider, broker, write-only value entry | Proposed design only, deferred to the phases listed in `docs/design/secrets-and-credentials.md` section 12. |
| Deployment, GitHub Actions, OIDC, enterprise features | Stages G, I and J. Not in scope. |

## File ownership

| Developer | Branch | Worktree | Owns |
|---|---|---|---|
| developer-02 | `agent/dev-02/gap-backend` | `.claude/worktrees/gap-dev-02` | `api/app/**` (routes, services, db, discovery), `api/migrations/versions/` (new revision only), `api/tests/**` for these tasks |
| developer-01 | `agent/dev-01/gap-web` | `.claude/worktrees/gap-dev-01` | `web/app/**`, `web/components/**`, `web/lib/**`, `web/e2e/**` for these tasks |

Shared files: none planned. If a change to a file outside an owner's list is needed, stop and tell the Tech Lead before editing.

## Dependency order

- developer-02: GAP-4 (migration) first, then GAP-1, GAP-3 (API), GAP-5, GAP-6.
- developer-01: GAP-2 and the UI part of GAP-3 against the GAP-1 and GAP-3 API contract. It can start the UI with a stub. It rebases on developer-02's branch when the API lands.

## Tests (targeted, during implementation)

- GAP-1: unit tests for uniqueness, project scoping (cross-project returns 404), and the stack source check.
- GAP-3: refusal of an ARN and of a 12-digit account ID in the role field.
- GAP-4: migration applies on a clean database and rejects a duplicate state key.
- GAP-5: a fixture root with a lock file reports presence only, and never the content.
- GAP-6: each new operation is on the allowlist and the others are refused.
- GAP-2: component tests for the empty, error and success states.

## Acceptance (after Stage C/D closure, with Stage E)

Combined integration, browser and E2E runs. Not run on the closure branch. Each GAP item is "built, awaiting combined test" until then.
