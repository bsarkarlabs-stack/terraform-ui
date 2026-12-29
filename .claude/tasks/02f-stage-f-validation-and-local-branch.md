# Stage F - Independent validation

Master clauses: 17.14. Cases: [test plan](TEST_PLAN.md). Register: [TASKS.md](../../TASKS.md).

| ID | Writer | Verifier | Needs | Work | Case | State |
|---|---|---|---|---|---|---|
| F01 | Karan | Zoya | E04 | Check changed paths, type, size, stacks, roots, dependencies and forbidden content before init | T-F01 | UNVERIFIED |
| F02 | Omkar | Zoya | E04 | Build isolated validator with offline provider mirror, approved local modules and immutable lock inputs | T-F02 | UNVERIFIED |
| F03 | Karan | Zoya | F01,F02 | Run check-only formatting, pinned TFLint, Trivy and backend-disabled offline init and validate | T-F03 | UNVERIFIED |
| F04 | Kabir | Zoya | F01 | Unify T-F10-01 response shape and bounded correction feedback to Cursor | T-F04 | UNVERIFIED |
| F05 | Karan | Zoya | F03,F04 | Implement local Git promotion, base verification, advisory locking and recovery | T-F05 | UNVERIFIED |
| F06 | Neha | Ritu | F05,C02 | Integrate progress, validation report, corrected submission and local branch panel | T-F06 | UNVERIFIED |
