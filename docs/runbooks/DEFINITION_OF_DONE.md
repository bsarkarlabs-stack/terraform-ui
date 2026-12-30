# Developer handback gate (mandatory before any task counts as returned)

A handback that misses an item is rejected and goes back to the same developer, not to QA.

1. **Before coding:** list the acceptance conditions from the task and its T-case, plus the abuse cases that apply: wrong role or project, malformed or hostile input, stale or replayed data, concurrency, timeout or crash part-way, untrusted files and repository config, secrets in environment or logs.
2. **Tests:** each listed condition has a test that fails without the change. No stubbing of the security check or rule under test. Simulated parts are named.
3. **Wired:** the behaviour is reachable through the real application path (router, `main.py`, UI or worker), proven by one test through that path. A module nothing calls is not done.
4. **Neighbours:** run the existing test files that import the changed modules, not only your new file. Run lint and type checks.
5. **Identifiable revision (D-037):** verify on a commit SHA, or on `git archive HEAD` plus only your files with SHA-256 of those files. A dirty tree does not block a task handback. Say which foreign changes the result depends on.
6. **Finished runs only:** no handback while a test is still running, and no "no result" items.
7. **Report:** a table of condition, test, PASS / FAIL / NOT RUN, then files changed. NOT RUN and FAIL items mean the task is not returned.

## Automated part
`scripts/handback-gate.sh NAME FILES.txt TESTS.txt [ALLOWED_XFAILS]` tests HEAD plus only your files and
rejects failures, skips, unexpected xfails and empty runs. Put its output in your handback. It covers API
tests and ruff only: wiring, abuse cases, web and browser checks are still checked by hand.

## Checklist from defects already found
- git on agent-writable content: hooks, fsmonitor, filters, external diff and textconv off; secret-free env.
- Multi-phase checks pass only when every phase reported a result; test with long output.
- Every external process has a wall-clock limit; test a hang.
- A refused or stale result performs no side effect (no branch, no state change).
- Database triggers use qualified names and a fixed `search_path`.
- Rules enforced by one create path are enforced by all (web, API, MCP).
