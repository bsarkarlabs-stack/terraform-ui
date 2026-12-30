# QA findings: localhost review (Ritu Saxena, browser and UX)

Note 2026-12-30 D-026: current release is desktop/laptop only. The 390 px rows below are historical. Mobile Playwright is optional and out of scope for this release.

Scope: T-A01, T-A02, T-A03 (partial). Target: running `sbe-live` stack, web `http://127.0.0.1:3000`, API `:8000`.
Source revision: HEAD `66f539c` with uncommitted changes. The image was not matched to a commit, so no case is signed off on a stated revision.
Tool: Playwright, headless Microsoft Edge, throwaway scripts (deleted). No product code changed. Stack not stopped, restarted or rebuilt.

## Coverage and counts

Identity: `local-owner` (project admin) only. Viewports: 1280px and 390px.

| Check | 1280 | 390 | Result |
|---|---|---|---|
| Page loads (28 paths, including unknown ids) | 28 | 28 | No page-level sideways scroll. No unlabelled input found |
| Keyboard-only subnet form | to request detail | to Submit button (not pressed) | Pass, see F7 |
| Subnet CIDR errors (outside VPC, overlap x2, prefix, format, empty, host bits) | 7 | 7 | All refused |
| Security group: broad, invalid and port cases, plus 1 narrow valid | 9 | 9 | Bad input refused, valid input reached review (not submitted) |
| Empty submit on admin and onboarding forms | 6 | 6 | All refused |
| Secret-like summary in New change | 1 | 1 | Refused, see F8 |

Verdict: T-A01 incomplete, T-A02 FAIL (F1), T-A03 FAIL (F2).

Not run: loading and API-unavailable states (stack must stay up), denied role or second identity, a screen reader, automated contrast scan, user removal, submit of a generic or security-group request, submit of a duplicate CIDR.

Demo data added by this run (both Pending): `req-3957175e` (subnet, unified-uat) and `req-581896f9` (aws_instance, client-sandbox, from F2). One refused discovery attempt was made on client-staging.

## Findings

### F1. High: New change cannot create a subnet
- Page: `/requests/new?project=proj-demo&target=unified-uat&type=aws_subnet`, both viewports.
- Steps: enter a summary, press Create change request.
- Actual: `vpc_id (required)` is disabled with no options, so submit returns "This field is required". VPC and subnet selectors for security group and instance are disabled too.
- Contrast: `/catalog/subnet` for the same target offers `vpc-mock-01` and submits. `GET .../targets/unified-uat/selectors/vpc` returns `[]` while `.../vpcs` returns the VPC.
- Likely: `api/app/services/inventory.py` (selector eligibility), `api/app/routers/subnets.py`, demo seed, `web/components/NewChangeForm.tsx`.

### F2. High: changing Target on New change does not retarget the request
- Page: `/requests/new`, seen at 1280.
- Steps: open with `target=client-sandbox&type=aws_instance`, choose Unified UAT in Target, do not press Show form, enter summary and instance_type, press Create change request.
- Actual: the request is created for `client-sandbox` (`req-581896f9`). The selector showed Unified UAT. There is no review step. Only the small "Target: ..." line shows the old value.
- Expected: submit is blocked, or the form reloads on change.
- Likely: `web/app/requests/new/page.tsx`, `web/components/NewChangeForm.tsx`.

### F3. High (demo): subnet and security-group forms open empty by default
- Page: `/catalog/subnet`, `/catalog/security-group`, both viewports.
- Steps: open from the Resource catalog.
- Actual: the first target (Client sandbox) is preselected and shows "No VPC is registered". Only Unified UAT has one, and the user must pick it and press "Show VPCs for this target". An unknown `?target=` also silently falls back.
- Likely: `web/app/catalog/subnet/page.tsx`, `web/app/catalog/security-group/page.tsx` (default to a target with a VPC).

### F4. Medium: `/settings` redirects to a project that does not exist
- Steps: open `/settings`.
- Actual: redirect to `/projects/sbe/settings`, HTTP 404. `app/settings/page.tsx` is unreachable. No sidebar link points to it.
- Likely: `web/next.config.ts` line 13 (hard-coded `sbe`).

### F5. Medium: field errors are not tied to their inputs
- Pages: subnet form (all fields except Summary), New project, AWS accounts, Users, Environments (in part).
- Actual: inputs get `aria-invalid` but no `aria-describedby`. On the subnet form the live status only says "Fix the fields above".
- Likely: `web/components/SubnetForm.tsx`, `ProjectForms.tsx`, `TargetForms.tsx`, `ManageForms.tsx`.

### F6. Medium: demo data is not clearly labelled
- Pages: all.
- Actual: the banner says "Connected to the platform API. Pages marked Pending show integrations that are not built yet." Nothing says the data is mock. Only names such as `mock-region` and "Mock:" summaries hint at it. No page is visibly "marked Pending" in the sidebar.
- Likely: `web/components/LayoutData.tsx`.

### F7. Low: focus is lost after navigation
- After "Show VPCs for this target" and after Submit request, focus is on `body`. A keyboard user then tabbed 20 times at 1280px to get back to the VPC field.
- Likely: `web/components/SubnetForm.tsx`, `use-reviewed-submit.ts`.

### F8. Low: secret refusal gives no reason
- New change with `password=... AKIA...` in Summary shows only "The platform did not accept these values." No field is marked and the text stays in the input.
- Likely: `web/components/NewChangeForm.tsx` and its server action.

### F9. Low: messages and formatting
- Empty CIDR shows the raw text "String should have at least 1 character" (`api/app/routers/subnets.py`).
- `::/0` is refused with "IP address is not valid IPv4" rather than a broad-ingress or IPv4-only message.
- Timestamps show as raw ISO with microseconds on dashboard, requests, detail and audit.
- Users page shows an enabled Remove button on the signed-in admin's own row, although the page says this is not allowed (not clicked).

### F10. Observation: preview check ignores open requests
- After creating a subnet request for `10.10.201.0/24`, the form still reports the same CIDR as accepted. Submit was not tried, so the duplicate guard is unverified.

## No defect seen
- Console: no page errors. Console errors were only the expected 404s and F4.
- Dead links: 66 internal links checked, only the `sbe` and unknown-project settings links returned 404.
- Mobile menu opens by Enter, closes by Escape and after navigation. Wide tables scroll inside their wrapper.

## Retest
Repeat the steps under F1 to F4 on the rebuilt revision at 1280px and 390px, and record the commit SHA.
