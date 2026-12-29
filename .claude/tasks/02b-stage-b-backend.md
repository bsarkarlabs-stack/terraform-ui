# Stage B - Backend and database

Master clauses: 17.1-17.12. Cases: [test plan](TEST_PLAN.md). Register: [TASKS.md](../../TASKS.md).

| ID | Writer | Verifier | Needs | Work | Case | State |
|---|---|---|---|---|---|---|
| B01 | Arjun | Aman | R03,A01 | Review the full Alembic graph, restricted runtime grants and fresh installation | T-B01 | UNVERIFIED |
| B02 | Sana | Aman | B01 | Enforce local-only identity, project and target roles and default-deny behavior | T-B02 | UNVERIFIED |
| B03 | Rohan | Aman | B02 | Unify portal and Cursor requests, provenance, normalization and idempotent writes | T-B03 | UNVERIFIED |
| B04 | Arjun | Aman | B03 | Enforce atomic claim, job, attempt, lease, audit, state version and monotonic epoch | T-B04 | UNVERIFIED |
| B05 | Tanvi | Aman | B04 | Implement heartbeat, expiry, release, failure and safe recovery on startup and intervals | T-B05 | UNVERIFIED |
| B06 | Rohan | Aman | B03 | Unify the replay cursor and enforce target-specific live events and immutable history | T-B06 | UNVERIFIED |
| B07 | Nikhil | Aman | B01,B05,B06 | Make Compose boot and restart reliable across db, migrate, api and web | T-B07 | UNVERIFIED |
