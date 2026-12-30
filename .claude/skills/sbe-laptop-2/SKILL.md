---
name: sbe-laptop-2
description: Working procedure for the Laptop 2 development team on branch parallel-development.
---

# sbe-laptop-2

Full plan: docs/LAPTOP_2_DEVELOPMENT_PLAN.md. Use this page for the daily loop.

## Lead, for each task
1. Clean tree, then `git pull --ff-only origin parallel-development`.
2. Check that the task's wave is open, and its dependency, files and contracts (sections 7 and 8). Give one writer one set
   of files. Put unfinished features behind their flag, off by default. Edit the two
   `extensions.py` files only when FLAG-1 is `PASS` in docs/TASK_REGISTER.md.
3. Give developers and testers a short packet: task, files, conditions, test case, commit.
4. Review the diff. Send it to a tester who wrote none of it.
5. Run the complete local Docker check in section 9 on that commit.
6. After QA PASS on the commit: update docs/handoff/LAPTOP_2_HANDOVER.md, push to `parallel-development`, compare the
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
- Push to `dev`, `staging`, `uat` or `main`, force push, rebase shared commits, reset, clean, delete volumes or branches.
- Edit restricted files, coordination documents or Terraform files.
- Use real AWS, GitHub deployment, identity provider or client access.
- Turn a flag on by default, mark a feature accepted, or use a flag to switch off protection.
- Weaken a test, or count a skip, xfail or fixme as a pass.
- Print or commit a secret.
