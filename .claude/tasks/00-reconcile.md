# Stage R - Recover and verify the baseline

Master clauses: 18. Cases: [test plan](TEST_PLAN.md). Register: [TASKS.md](../../TASKS.md).

| ID | Writer | Verifier | Needs | Work | Case | State |
|---|---|---|---|---|---|---|
| R01 | Aarav | Naina | - | Inventory local branch, remotes by approved identity, HEAD, tree, worktrees, dirty files and reported checkpoints | T-R01 | UNVERIFIED |
| R02 | Kavya | Naina | R01 | Review 009b7ce decisions and tasks, 956d5d0 conflicts and 128141d coverage from local Git objects if present | T-R02 | UNVERIFIED |
| R03 | Nikhil | Aman | R01 | Verify Windows prerequisites, local Docker Desktop, Node, Python, locks, executable bits and Compose topology | T-R03 | UNVERIFIED |
| R04 | Meera | Naina | R03 | Collect API, web, Playwright and security cases and establish a pre-fix baseline | T-R04 | UNVERIFIED |
| R05 | Kavya | Meera | R02,R04 | Reproduce reported unit, event and stale branch failures and map each to a current task | T-R05 | UNVERIFIED |
| R06 | Aarav | Naina | R01 | Verify agents and skill resolution, assign one writer per path and establish the 20-minute alignment check | T-R06 | UNVERIFIED |
