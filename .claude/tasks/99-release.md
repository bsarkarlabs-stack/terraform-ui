# Stage Z - Release, publish and verify

Master clauses: 18. Cases: [test plan](TEST_PLAN.md). Register: [TASKS.md](../../TASKS.md).

| ID | Writer | Verifier | Needs | Work | Case | State |
|---|---|---|---|---|---|---|
| Z01 | Kavya | Meera | R06,C04,D05,E04,F06,I04,G04,H01,H02,H03,J01,J02,K05 | Reconcile every stage and gap against one integrated release candidate | T-Z01 | UNVERIFIED |
| Z02 | Meera | Naina | Z01 | Run the entire final local suite including real PostgreSQL, browser, isolated runner and synthetic integrations | T-Z02 | UNVERIFIED |
| Z03 | Aarav | Naina | Z02 | Publish the exact verified platform candidate to the approved remote default branch | T-Z03 | UNVERIFIED |
| Z04 | Vikram | Meera | Z03 | Test a fresh checkout of the published revision and issue the final evidence report | T-Z04 | UNVERIFIED |
