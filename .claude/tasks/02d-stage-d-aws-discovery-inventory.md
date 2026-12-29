# Stage D - Inventory and identity

Master clauses: 7.1, 17.15. Cases: [test plan](TEST_PLAN.md). Register: [TASKS.md](../../TASKS.md).

| ID | Writer | Verifier | Needs | Work | Case | State |
|---|---|---|---|---|---|---|
| D01 | Aditya | Aman | C01,B02 | Implement read-only discovery interface with controlled paginated AWS responses and isolated Git metadata | T-D01 | UNVERIFIED |
| D02 | Aditya | Zoya | D01 | Implement S4 classification for configuration-only modify, managed change and controlled import | T-D02 | UNVERIFIED |
| D03 | Ananya | Ritu | D01,A02 | Bind selectors to target data and migrate mock-registry consumers before retirement | T-D03 | UNVERIFIED |
| D04 | Neha | Ritu | D02,D03,C02 | Refresh inventory safely with visible provenance, errors and change-impact previews | T-D04 | UNVERIFIED |
| D05 | Meera | Naina | D04,C04 | Close S-6, S-7 and the D portion of S-8 with independent evidence | T-D05 | UNVERIFIED |
