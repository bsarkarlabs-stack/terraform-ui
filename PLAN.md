# Delivery plan · autonomous local completion

> Two laptops work in parallel ([task register](docs/TASK_REGISTER.md), [dependency analysis](docs/DEPENDENCY_ANALYSIS.md)). Code moves `dev` -> `staging` -> `uat` -> `main` ([gates](docs/runbooks/RELEASE.md)). "Publish" below means the last of these steps.

**Goal.** Complete the application through K, test end to end with dummy external services, publish the exact passing platform revision to its verified default branch and verify a fresh checkout. No user decisions or external credentials are needed to exercise the local product.

Use the [master plan](SBE_AI_Terraform_Platform_Architecture.md) as the product contract. The [task register](TASKS.md) controls execution. The [gap review](docs/GAP_REVIEW.md) identifies known risks. This plan supersedes any old staffing, session, branch and approval choreography.

## Delivery order

| Work | Primary lead | Required result |
|---|---|---|
| R01–R06 · protect and verify | Aarav | Actual revision and working changes preserved, timer verified or fallback recorded, local baseline collected. |
| A01–A03 · dashboard | Kavya | Usable and accessible UI for all key screens. No fake live controls. |
| B01–B07 · backend | Kavya and Vikram | PostgreSQL 16, one verified migration head, restricted runtime, durable scoped requests, SSE and recovery. |
| C01–C04 · connected portal | Kavya and Meera | Both origins, browser lifecycle, event and identity evidence, reasoned C decision. |
| D01–D05 · inventory | Kavya | Controlled discovery, S4 routing, selector and impact tests. D evidence recorded separately. |
| E01–E04 · Cursor integration | Kavya | Complete simulated round trip and lost-session handling with genuine IDE test pending. |
| F01–F06 · validation | Vikram and Kavya | Real safe offline checks where available, feedback, protected local Git and recovery. Distinguish genuine F5-3. |
| I01–I04 · continuous hardening | Vikram | Local review, access isolation, secret safety, hardened runtime and explicit live gate. Start when R03 is ready. |
| G01–G04 · deployment controls | Kavya | Working local workflow adapter and real application enforcement of synthetic policy decisions. |
| H01–H03 · pilots | Meera | Subnet, dedicated EC2, shared SG and import journeys on isolated demonstrators. |
| J01–J02 · later capabilities | Kavya and Vikram | Simulated background work, identity, client lifecycle and database security policy. |
| K01–K05 · self-service | Kavya | Start after C/B contracts. Resolve registry, mapping and tenant settings independently of live services. |
| Z01–Z04 · delivery | Aarav and Meera | Candidate audit, full regression, protected platform publication and fresh-checkout verification. |

## What the team does on every assignment

1. Confirm dependencies, reviewer and write boundaries. Verify evidence before rewriting an existing implementation.
2. Write or preserve a failing assertion. Implement the smallest complete solution. Cover error states, permissions and restart behavior where applicable.
3. Run the relevant checks on real application components. Use doubles only at external boundaries. A stubbed success screen cannot pass.
4. Review the diff independently. Fix findings, retest, integrate in dependency order and update the task sheet and [evidence ledger](docs/EVIDENCE.md).
5. Naina compares active work with the approved scope and reports corrections. Address them before the next conflicting change. Continue unrelated work while a dependency is unavailable.

## Local completion and genuine acceptance

A task can be **VERIFIED** (D-037) after implementation, required targeted tests, dependency validation and independent QA on an identifiable revision. Formal milestone acceptance still needs the full regression in [RELEASE.md](docs/runbooks/RELEASE.md). A genuine integration remains **built, awaiting real test** until its own evidence exists. A true external prerequisite blocks only its dependent operation. Never mark a simulated approval, cloud discovery, plan, apply, remote push or manual Cursor session as genuine.

The local completion goal includes the later independent product paths. It does not authorize opening the live gate or substituting fabricated facts. An unavailable required local check remains a local blocker. A real account is unnecessary for the simulated suite.

## Resource and token budget

Default to one coordinator and only the specialists with independent ready work. Share a compact task packet instead of the complete chat. Select changed paths and named tests. Cache version-matched facts. Collect logs locally and transmit focused evidence. Run one heavy Compose or browser regression at a time unless verified capacity allows more. The 20-minute review consumes a delta, never a complete repeated analysis. Finish with full tests even when saving tokens.
