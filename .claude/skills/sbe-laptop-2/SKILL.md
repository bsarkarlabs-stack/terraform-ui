---
name: sbe-laptop-2
description: Working procedure for the Laptop 2 development team on branch parallel-development.
---

# sbe-laptop-2

Full plan: docs/LAPTOP_2_DEVELOPMENT_PLAN.md. Use this page for the daily loop.

## Lead, for each task
1. Clean tree, then `git pull --ff-only origin parallel-development`.
2. Check the task's dependency and files (sections 7 and 8). Give one writer one set of files.
3. Give developers and testers a short packet: task, files, conditions, test case, commit.
4. Review the diff. Send it to a tester who wrote none of it.
5. After QA PASS on the commit: update docs/handoff/LAPTOP_2_HANDOVER.md, push to `parallel-development`, compare the
   remote SHA, tell the user the task ID and SHA, start the next task.

## Developer
1. Check existing behaviour first. List conditions and abuse cases.
2. Build the full behaviour through the real route or screen. Use a test that fails without the change.
3. Run focused tests, tests of changed modules, lint and types. Return a condition, test, result table.

## Tester
1. Work on the exact commit. Do not edit product code or tests.
2. Run functional, database, security and affected regression checks; browser checks at 1280 px where relevant.
3. Return PASS, FAIL or NOT RUN per condition, with command, counts and exit code.

## Never
- Push to `main`, force push, rebase shared commits, reset, clean, delete volumes or branches.
- Edit restricted files, coordination documents or Terraform files.
- Use real AWS, GitHub deployment, identity provider or client access.
- Weaken a test, or count a skip, xfail or fixme as a pass.
- Print or commit a secret.
