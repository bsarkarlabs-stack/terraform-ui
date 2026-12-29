# Stage I - Hardening and live gate

Master clauses: 11, 17.10. Cases: [test plan](TEST_PLAN.md). Register: [TASKS.md](../../TASKS.md).

| ID | Writer | Verifier | Needs | Work | Case | State |
|---|---|---|---|---|---|---|
| I01 | Omkar | Zoya | R03 | Review image digests, dependency locks, non-root execution, headers and CSP | T-I01 | UNVERIFIED |
| I02 | Arjun | Aman | B02,B06 | Reconcile RLS decision, role grants, audit immutability and target scope | T-I02 | UNVERIFIED |
| I03 | Sana | Zoya | B02 | Enforce references, rotation, redaction and test-only identity isolation | T-I03 | UNVERIFIED |
| I04 | Vikram | Zoya | I01,I02,I03,F02 | Review the whole platform for local security readiness and outstanding live prerequisites | T-I04 | UNVERIFIED |
