---
name: postgresql-alembic
description: PostgreSQL schema, Alembic migration and database-permission rules for the SBE platform. Use when adding or changing a table, constraint, index, migration, role, or query that touches PostgreSQL, or when reviewing a migration chain.
---

# PostgreSQL and Alembic rules

- Migrations live in `api/migrations/versions/`. Do not use `api/alembic/`.
- Before adding a migration, run `alembic heads` from `api/` and confirm the single head. Choose a new revision ID that
  nothing uses. Never reuse an ID, and never edit a migration that has been applied or merged.
- Migrations run as the `sbe` role. The runtime connects as `sbe_app`, which must not own tables or run DDL.
- Enforce integrity in the database: foreign keys, unique constraints and check constraints. Cross-project references
  must be checked so a row in one project cannot point at a row in another.
- Test against real PostgreSQL 16 in your own Compose project and test database (`sbe_test`). SQLite or in-memory stores
  are allowed only in development or test environments that are explicitly configured.
- Add a migration test that upgrades to head and downgrades one step, plus a constraint test for each new rule.
- Keep secrets out of rows. Store only references (for example, `credential_ref` names), never values.
- Audit and session history is append-only. Do not add a delete path for it.
- Record every schema change in the phase file and `status.md` before implementing it.
