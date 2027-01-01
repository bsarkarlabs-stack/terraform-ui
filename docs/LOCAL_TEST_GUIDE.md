# Local test guide (Laptop 1, localhost)

Status: this guide is a working checklist, not a claim of completion. Each row says what was actually verified and what is still open. Nothing here is VERIFIED unless the row says so with a commit and a test run.

## 1. Start the app

The local stack runs as Docker Compose project `sbe-aarav-live`. It is rebuilt every 5 minutes by the deploy loop when HEAD changes in code paths.

- Web: http://localhost:3000
- API health: http://localhost:8000/health (should return `{"status":"ok"}`)
- Feature flags: API endpoint http://localhost:8000/api/v1/features lists each flag as true or false.

Flags are set in the local, git-ignored `.env` as `SBE_FEATURE_FLAGS=<comma list>`. Changing it needs an API restart. The code defines 19 flags (the original 16, plus `workspace_mode`, `project_wizard` and `aws_profile_status`). All 19 are on for the local stack as of this guide.

Never edit or print `.env` values in a shared log. Do not run terraform apply. The app uses dummy HCL fixtures only.

## 2. Quick smoke check (2 minutes)

Open each URL and confirm it loads without a server error:

| URL | Expected |
|---|---|
| http://localhost:3000/ | Home loads |
| http://localhost:3000/requests | Request list loads |
| http://localhost:3000/inventory | Inventory loads |
| http://localhost:3000/environments | Environments loads |
| http://localhost:3000/settings | Settings loads |
| http://localhost:3000/onboarding | Onboarding loads; Connect step shows the "Connection references" panel |
| http://localhost:3000/sign-in | Sign-in form loads |
| http://localhost:3000/requests/req-ae91a968?project=proj-demo | Request page loads; cursor context and recovery timeline sections appear |

## 3. Feature checklist

Status key: **Browser checked** = a desktop browser run passed. **API checked** = the endpoint returned the expected status. **Code only** = built and unit-tested on the host, not run on localhost. **Open** = not run.

| Area | What to test | Expected | Status |
|---|---|---|---|
| Dashboard and requests (A01–A03) | Open a request, move through its steps, check live status updates | Page updates without reload | Browser checked on an older disposable stack; re-check on localhost open |
| Withdraw a request (D-043) | Request page, Withdraw section, then Withdraw request, Yes, withdraw | Request ends Rejected; history kept | **Browser checked** on localhost (2 of 2, ce7722a). Only the creator or a project admin sees the button; others see why |
| Connected dashboard (C02) | Open the dashboard, modify a request | Review, then submit | Open. Last run failed; fix committed, rerun pending |
| Inventory and discovery (D01–D04) | Open inventory, filter, open a resource | Lists resources, shows details | QA PASS on an older revision; localhost check open |
| Connection references (K03) | Onboarding Connect step, as admin | Save form, saved list, Test and Retry | Code only. Needs `onboarding_connections` and `connection_tests` (both on) |
| Disconnect a reference (K05) | Onboarding Connect step, as admin, click Disconnect twice | Second click removes it and the list refreshes | Code only. Runs only with the QA marker on a disposable stack; refused on your laptop |
| Cursor context (E02) | Request page, cursor context section | Read-only context of the request | API checked (200). UI open |
| MCP token rotation (I03) | /platform/mcp-token (page only, do not rotate on your own laptop) | Rotate form visible, no new token before rotating | **Browser checked** (read only) |
| Background run page (J01) | Request page, background run | Page loads with no error; no job is queued by viewing it | **Browser checked** (read only) |
| Client lifecycle (J02) | /clients (view only; do not provision or archive on your laptop) | Client list loads; invalid slug refused in the form | **Browser checked** (read only) |
| Recovery timeline (E04) | Request page, recovery timeline section | Timeline after simulated agent loss, read only | API checked (200). UI open |
| Validation feedback (F06) | A request with a failed validation | "Correction feedback" panel with the Cursor sentence | Real validator result seen on a dummy request (provider_block, path_outside_stack). Correction and resubmit not run yet |
| Plan and approval (G02/G04) | Request plan page, approval steps | Approve through the API, then apply uses the approval | Plan page "no plan yet" **browser checked**. Simulate, approve, reject not run on localhost. Host tests pass; database run pending |
| Simulated apply (G03) | Run apply after an approval | Simulated result only | Code only. Database run not done |
| Background runs (J01) | Background runs page or API | Job state changes | Code only. Database run not done |
| Sign-in (J02) | /sign-in with a local login | Session cookie set; disabled user refused | Code only. Database lookup not run |
| Subnet pilot (H01) | Subnet form, plan step | Plan shown, no real apply | Code only |
| EC2 pilot (H02) | Projects > EC2 pilot | Eligibility answer | Code only |
| Shared SG pilot (H03) | Not wired to a page yet | — | Open |
| Activation (K04) | Project activation | Activation state changes | Code only |
| Security | Non-admin cannot see admin-only actions; other tenants' data not shown | Refused or hidden | Open |

## 4. Known gaps

- No failed-validation request on localhost, so F06 cannot be checked yet.
- Tenant isolation (GAP-20): 38 database tests passed on PostgreSQL 16 with a restricted role. The tenant model is two projects under one user; there is no tenant table yet (a schema decision).
- Submitted-by: the request history shows the agent name that submitted a change, not the client type (for example Cursor). Recording the client type is not built yet.
- Database-backed checks (sign-in lookup, approvals, background runs) have not run in a container.
- Several pages were built behind flags and have not had a browser run.
- The shared security-group pilot has no page yet.

## 5. How to report a problem

Write: page URL, what you did, what you expected, what happened, and a screenshot if you can. Send it to the PM. Do not paste `.env` values.
