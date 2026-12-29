# Database rules

Contract: master sections 17.4, 17.5, 17.8, 17.11. Verify physical names in `api/migrations` before relying on this.

1. PostgreSQL 16. One reviewed Alembic head. Applied revisions are never edited.
2. Global users and project identities anchor project and target memberships. Business rows are project-scoped; project-owned children use composite foreign keys.
3. `request_events` records transitions, `platform_events` drives client replay, `audit_events` records accountability.
4. Claim is compare-and-set on state version in one transaction: one lease, one open job, one active attempt, history, audit, replay event.
5. Epoch fencing rejects stale writers. Only a digest of the lease token is stored.
6. Roles: the migration owner owns objects. Runtime role `sbe_app` owns nothing, has no DDL and no blanket DELETE; any narrow delete grant needs a recorded reason.
7. Immutable tables reject UPDATE and DELETE through triggers and grants.
8. RLS decision: OPEN. Must be recorded in docs/decisions.md before stage I closes (task I02).
