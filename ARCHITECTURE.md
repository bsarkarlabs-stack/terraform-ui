# Architecture map for implementers

The [master plan](SBE_AI_Terraform_Platform_Architecture.md) contains product scope and stage gates. This map ties responsibilities to the reported checkout. Verify paths on the current revision. Preserve working services and avoid duplicate repository trees.

## Control flow

```mermaid
flowchart TD
  W["Web portal"] --> Q["Authorized request service"]
  M["Private MCP"] --> Q
  Q --> D[("PostgreSQL 16")]
  D --> S["Scoped SSE and replay"]
  S --> W
  D --> C["Cursor session and lease"]
  C --> V["Scoped workspace revision"]
  V --> F["Isolated validation"]
  F -->|Correction| C
  F -->|Verified| G["Local request branch"]
  G --> X{"Execution mode"}
  X -->|Current| T["Synthetic workflow and audit"]
  X -->|Genuine gates only| P["Protected plan and approval"]
  P --> A["Exact apply and verification"]
```

## Ownership by boundary

| Boundary | Expected location | Responsibility | Test |
|---|---|---|---|
| Project UI | `web/app`, `web/components`, `web/lib` | Typed screens, current target, server events, user-visible failure states, schema forms and review. | T-A02, T-C02, T-D03 |
| Identity and requests | `api/app/auth`, `routers`, `schemas`, `services` | Authenticate, authorize each request, normalize input, enforce transitions and idempotency. | T-B02–T-B06 |
| Data | `api/migrations`, `api/app/db`, `db/init` | Global identity, scoped references, append-only history, restricted roles and one reviewed head. | T-B01, T-I02 |
| Inventory | `api/app/discovery`, `integrations`, `registry` | Cache provenance, parse authorized source, merge conservatively, avoid state, invalidate stale data. | T-D01–T-D04 |
| Cursor | `api/app/mcp_server.py` and session services | Private tools, lease fencing, reference-only credentials and scoped workspace. | T-E01–T-E04 |
| Validation | Existing domain and adapter modules | Check metadata, pre-init rules, deny egress, compare base, return bounded diagnostics and record local branch. | T-F01–T-F06 |
| Workflow | Application interfaces, fake runner and local bare Git | Simulate OIDC, signed callbacks, plan binding, independent approval, state serialization and verification. | T-G01–T-H03 |
| Client lifecycle | Project settings, memberships and connection services | Segregated configuration, fake identity, offboarding, background executor and revocation. | T-J01–T-K05 |

## Routing and invariants

- Treat the platform repo, client Terraform source, automation source and request fixture repo as four different identities. The platform release procedure touches only the verified platform destination.
- Recheck actor, project, target and applicable role for every lookup, event and action. Store secret references and opaque account handles. Never accept caller-selected paths or apply credentials.
- Treat a source-defined address and an observed AWS resource as different evidence. S4 permits configuration-only modify on a verified source even with unknown deployment. An unmanaged observation gets controlled import only.
- The application and Claude team never generate Terraform. The test Cursor double selects existing controlled fixture revisions. Validation uses check-only formatting. A rejected diff returns to the writer without auto-repair.
- A workflow run binds the approved revision, workflow, project, environment, target, state, expiry and plan digest. Replanning invalidates old decisions. Uncertain application leads to reconciliation.
- Use explicit test-only adapters with denied cloud egress and no fallback to machine credentials. The real deployment boundary remains disabled throughout this assignment.

See [data rules](docs/design/database.md), [secret handling](docs/design/secrets-and-credentials.md) and [local integrations](docs/runbooks/DUMMY_INTEGRATIONS.md).
