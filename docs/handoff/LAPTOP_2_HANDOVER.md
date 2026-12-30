# Laptop 2 handover

Writer: Laptop 2 only (Development Lead). Laptop 1 reads it and answers in `docs/TASK_REGISTER.md`. Do not paste
secrets, tokens, `.env` values, account IDs or long logs here.

## Task state

| Task ID | State (Pending, Active, Completed, Blocked) | Developer | Independent QA | Branch commit SHA | Updated |
|---|---|---|---|---|---|
| L2-SETUP | Completed | Lead | NOT RUN (development only) | e90ef59 | 2026-12-30 18:26 IST |
| K01 | Active | Frontend | NOT RUN | - | 2026-12-30 18:26 IST |
| I03-A | Active | Backend | NOT RUN | - | 2026-12-30 18:26 IST |
| I02-A | Pending | Database | NOT RUN | - | 2026-12-30 18:26 IST |
| I01-A | Pending | Reliability | NOT RUN | - | 2026-12-30 18:26 IST |
| GRD-1 | Pending | Senior | NOT RUN | - | 2026-12-30 18:26 IST |
| K02 | Pending | - | - | - | - |
| K03 | Pending | - | - | - | - |
| PERF-01 | Pending | - | - | - | - |
| I02-B | Pending | - | - | - | - |
| K04 (wave 3, closed) | Pending | - | - | - | - |
| K05 (wave 3, closed) | Pending | - | - | - | - |
| I01-B (wave 3, closed) | Pending | - | - | - | - |
| I04-PREP (wave 3, closed) | Pending | - | - | - | - |
| J02 (wave 3, closed) | Pending | - | - | - | - |

## Requests to Laptop 1

Changes needed in a restricted file, scope questions, or blockers.

| No. | Task | File or decision | Exact change needed | Blocks work? | State |
|---|---|---|---|---|---|
| 1 | L2-SETUP | Docker Desktop / Laptop 1 QA | Run Docker, container pytest, Playwright and formal QA on Laptop 1 after Wave 1 code is pushed | No for development | Open |
| 2 | L2-SETUP | Host ruff / tsc baseline | Two E501 hits and LayoutProps tsc error exist on `e90ef59`; Laptop 2 will not edit those restricted files | No | Open |

## Handovers

Add the newest entry at the top. Copy this block.

### L2-SETUP · 2026-12-30 18:26 IST
Code commit:            pending this handover commit
Based on:               e90ef59a58b07f201eb0ea6a0164ae8fb7e8815f
Developer / QA:         Lead / NOT RUN (development only on this laptop)
What works now:         Isolated `parallel-development` worktree at `e90ef59`. Python 3.12 venv, npm ci, ignored `.env`, mock source and work folders are in place. Docker Desktop is not used.
Files changed:          docs/handoff/LAPTOP_2_HANDOVER.md
Shared files requested: none
Migration:              none
Dependency change:      none

| Condition | Test | Command | Passed / Failed / Skipped / xfail | Exit | PASS, FAIL or NOT RUN |
|---|---|---|---|---|---|
| Branch and baseline | ancestor 98e85f1 | git merge-base --is-ancestor 98e85f1 HEAD | ancestor true | 0 | PASS |
| Shell line endings | no CRLF .sh | git ls-files --eol "*.sh" | none | 0 | PASS |
| Python deps | venv install | pip install -r api/requirements-dev.txt | installed | 0 | PASS |
| Web deps | npm ci | npm ci | 367 packages | 0 | PASS |
| .env ignored | git check-ignore .env | git check-ignore .env | .env | 0 | PASS |
| Host ruff | ruff check . | api ruff | 2 E501 in Laptop 1 test files | 1 | FAIL (baseline, not edited) |
| Host mypy | mypy app | api mypy app | 99 files | 0 | PASS |
| Host vitest | npm test | web npm test | 575 passed | 0 | PASS |
| Host tsc | tsc --noEmit | web tsc | LayoutProps missing in layout.tsx | 2 | FAIL (baseline) |
| Host web lint | npm run lint | web eslint | clean | 0 | PASS |
| Host K/I unit sample | pytest K01 and I files | host pytest | 25 passed, 11 xfailed | 0 | xfail is not PASS |
| Docker stack | compose up | docker | - | - | NOT RUN |
| Container pytest | tests service | docker compose | - | - | NOT RUN |
| Desktop browser | Playwright | playwright | - | - | NOT RUN |

Self-test:              host checks above
Independent QA:         NOT RUN
Desktop browser:        NOT RUN
Local Docker check:     NOT RUN (no Docker on this laptop; Laptop 1 owns Docker QA)
Feature flag:           none
Security and regression: host sample only
Simulated parts:        mock source
Known defects:          baseline ruff E501 in `test_stage_f_conflict_and_validator.py` and `test_stage_f_context_and_trust.py`; baseline tsc LayoutProps
Not run, with reason:   Docker, container pytest, Playwright, browser, formal QA — development only; Laptop 1 will run those


```
### <TASK ID> · <date and time IST>
Code commit:            <full SHA tested by QA>
Based on:               <full SHA of the last commit received from Laptop 1>
Developer / QA:         <role> / <different role>
What works now:         <one or two sentences>
Files changed:          <list>
Shared files requested: <list or none>
Migration:              <number and down_revision, or none>
Dependency change:      <package and version, or none>

| Condition | Test | Command | Passed / Failed / Skipped / xfail | Exit | PASS, FAIL or NOT RUN |
|---|---|---|---|---|---|

Self-test:              <counts>
Independent QA:         <verdict, by whom, on which SHA>
Desktop browser:        <counts, identity used>
Local Docker check:     <fresh start, restart, migration, logs: PASS or FAIL each>
Feature flag:           <name, tested off and on, or none>
Security and regression:<counts>
Simulated parts:        <list>
Known defects:          <list or none>
Not run, with reason:   <list or none>
```
