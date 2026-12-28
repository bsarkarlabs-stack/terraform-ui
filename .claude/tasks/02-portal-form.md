# Phase M1: portal scaffold and first form

Goal: a running portal (web, api, db) with one real form: private subnet in an existing UAT VPC. Nothing is written to AWS or Git in this phase.
Blocked by: M0 exit check.

## Scope

Decision (owner, 28 Dec 2026): build the dashboard first with mock data. Live UAT data and account IDs are deferred until M0 inputs are provided.

- Step 1 (done in working tree, not yet pushed): `web/` Next.js app with dashboard, catalog, subnet form with live validation and HCL preview, change request list and detail, settings. All mock data, banner on every page. Unit tests (Vitest, 22 passing), lint, type check and production build pass.
- Step 2 (later): `api/` FastAPI, PostgreSQL, Docker Compose, live read-only VPC data, persisted requests and audit events.
- Out for M1: Cursor, Git commits, GitHub Actions, approval, apply.

## Tasks

- [ ] T-1.1 Repo layout: `web/` (Next.js + TypeScript), `api/` (FastAPI), `db/migrations/`, `docker-compose.yml`, `.env.example` (placeholders only)
- [ ] T-1.2 Docker Compose: `web`, `api`, `db`; health checks; no host ports except web and api
- [ ] T-1.3 DB schema and migrations: project, target, stack, request, approval (empty for now), conflict (empty for now), audit_event
- [ ] T-1.4 Project registry file (YAML) for SBE: targets `unified-uat` and `client-staging`; placeholders for IDs; loaded at startup
- [ ] T-1.5 Read-only AWS client (boto3) for VPCs, subnets, route tables; uses a profile with the read-only role; no write calls in code
- [ ] T-1.6 API: `GET /projects`, `GET /targets/{id}/vpcs`, `GET /targets/{id}/vpcs/{vpc}/subnets`, `POST /requests` (subnet type)
- [ ] T-1.7 Validation service: CIDR inside VPC CIDR, no overlap with existing subnets, AZ in region, route table belongs to VPC
- [ ] T-1.8 Web form: VPC dropdown, CIDR, AZ, route table; shows API errors next to fields
- [ ] T-1.9 Audit event on request creation (actor, request ID, target, outcome)
- [ ] T-1.10 Authentication placeholder: user identity from header in local dev only; real SSO decision recorded as open item
- [ ] T-1.11 Mark the UI clearly: "UAT read-only, nothing is deployed"

### Dynamic catalog (proposed; design in docs/design/dynamic-catalog.md; not started, owner review first)

- [x] T-1.12 Provider pin recorded as PROVISIONAL in decisions.md: 5.100.0, from the subnet fixture pin ~> 5.0. Owner may change it
- [x] T-1.13 Snapshot `api/app/registry/provider_schema/aws-5.100.0.json` (1526 types, 1.4 MB, built by `scripts/build-provider-snapshot.sh`). Checked: has aws_instance and aws_eks_cluster
- [x] T-1.14 Catalog API (states from `api/app/registry/catalog_policy.py`, not YAML; family grouping not built, the list is filtered by state and search): `GET /api/v1/catalog/resources` (state, family, provider version) and `GET /api/v1/catalog/resources/{type}/form`; states from a small YAML file of enabled and blocked types
- [x] T-1.15 Web catalog page reads the API (server side only). Views: Enabled (default), Discovered with search and a 100-row limit, Blocked. No hardcoded rows. Family grouping not built
- [x] T-1.16 Generic form renderer (preview only, disabled until D3) from the schema (required arguments first; optional arguments only if on the resource's allow-list); reuses the subnet validation pattern
- [x] T-1.17 Enabled as proof (provisional): `aws_instance` (EC2) and `aws_eks_cluster` (EKS, cluster only per O-3)

## Tests

- [ ] T1-01 Form lists only live UAT VPCs
- [ ] T1-02 CIDR outside VPC CIDR: 400
- [ ] T1-03 CIDR overlapping an existing subnet: 400
- [ ] T1-04 AZ outside region: 400
- [ ] T1-05 Browser sends VPC name; backend resolves account from registry
- [ ] T1-06 Request stored as Pending with audit event
- [ ] T1-07 Unauthorised user gets 403 on every endpoint
- [ ] S-05 Form API: bad types, long strings, unknown fields return 400, not 500
- [x] T1-09 New type from the snapshot is `discovered` and has no form (unit + API)
- [x] T1-10 A `discovered` resource has no form: 403, not 400 (refused by policy, not bad input). Tested
- [x] T1-11 A `blocked` resource stays blocked even if added to ENABLED (unit test)
- [x] T1-12 Form includes the required arguments and the allow-listed optional ones (unit + API)
- [x] T1-13 A snapshot with more types adds only discovered items; no enabled or blocked state changes (unit test)

## Done when

All T1 tests pass; unit and integration tests run in Docker Compose; `/code-review` run on the milestone diff.

## Open items

- SSO or other login method for the portal (owner decision)
- Dynamic catalog: O-1 to O-5 in docs/design/dynamic-catalog.md (owner decision before T-1.12)

## Log

- 2026-12-28, web unit tests (lib/*.test.ts): 22 pass. Lint, tsc, production build pass.
- 2026-12-28, S-05 and T1-02..T1-04 (API, api/tests): pass (30, then 32 with docs tests).
- 2026-12-28, docs gating: `/docs` 200 with APP_ENV=local; off by default; LAN not reachable.
- 2026-12-28, T-1.10 (auth): design options written in docs/design/auth.md; waiting for owner choice (D2). No code yet.
- 2026-12-28, T1-01 (staging lists no UAT VPCs) and T1-05 (unknown target on validate is 404): pass, 34 pytest.
- 2026-12-28, security headers on web (X-Frame-Options DENY, nosniff, Referrer-Policy, Permissions-Policy): verified on running container.
- Not yet run: browser visual check of the form (T1-08 not yet written); T1-05, T1-06, T1-07 need the persisted request and auth steps.
