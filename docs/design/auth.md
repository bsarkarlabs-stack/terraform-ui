# Design: login and project membership for the portal and API (D2)

Status: decided for the test phase (28 Dec 2026): no identity provider now; the owner's GitHub account is the only identity during testing; local only. See docs/decisions.md. Company SSO and per-person GitHub accounts come later. Dev identity code and T1-07 tests not built yet.

## Simple explanation (in Hindi)

- **Login (पहचान):** सिस्टम पूछता है "आप कौन हैं?" जैसे Google, Microsoft, या GitHub अकाउंट से साइन-इन। इसमें पासवर्ड और MFA कंपनी या GitHub सँभालता है, हम नहीं।
- **Membership (अधिकार):** सिस्टम पूछता है "आप किस project और किस target पर क्या कर सकते हैं?" यह हमारे database में रहेगा।

उदाहरण (सिर्फ़ समझने के लिए, नाम काल्पनिक):

| व्यक्ति | Project: SBE | Target: unified-uat | Target: client-staging |
|---|---|---|---|
| Person A | requester | requester | viewer |
| Person B | approver | approver | approver |
| Person C | admin | admin | admin |

- Person A request बना सकता है, approve नहीं कर सकता।
- SBE client या production के changes के लिए approver की सूची अलग से तय होगी, और requester उसमें नहीं होगा।

## आपसे क्या चाहिए (लॉगिन और membership के लिए, जब आप तय करें)

1. कंपनी का identity provider है या नहीं? (Google Workspace, Microsoft, Okta, या कुछ नहीं)
2. अगर नहीं है: हर व्यक्ति का GitHub username (ताकि GitHub से साइन-इन हो सके)।
3. Membership की सूची: हर व्यक्ति, किस project में, किस target पर, कौन सा role। यह सूची repo में न रखें; database या private config में रहेगी।
4. SBE और production के approvers: कम से कम दो लोग, और वे अपने request खुद approve नहीं कर सकते।
5. कर्मचारी जाने पर access कैसे हटे (offboarding), इसका नियम।

नोट: personal email या personal data repo में न डालें।
Scope: who can sign in, and which projects and targets a signed-in user may use.
Related: test IDs T1-07 (401 with no user; 404 for a user outside the project; 403 for a member whose role lacks the permission; see Known drift below), S-04 (tenant isolation), TEST_PLAN.md section 5.

## What must be true whatever option is chosen

1. The backend decides identity and permissions. The browser never sends a role, project or account as a trusted value.
2. Every endpoint except `/health` requires an authenticated user and a project membership check (T1-07).
3. Requester and approver are different people for SBE and production (separation of duties, PLAN_REVIEW section 3, item 1).
4. Sessions are server-side or in an HttpOnly, Secure, SameSite cookie. No tokens in `localStorage`.
5. State-changing requests (POST, PUT, DELETE) need CSRF protection.
6. Every login, logout, denial and permission change is written to the audit log.
7. Fail closed: if the identity provider is unreachable, nobody gets in. No "anonymous" fallback outside `APP_ENV=local`.

## Options

| Option | How it works | Pros | Cons | Fit |
|---|---|---|---|---|
| A. Company SSO (OIDC) | Users sign in with the company identity provider (for example Microsoft Entra ID, Google Workspace or Okta). The API validates the OIDC token and maps groups to roles. | Central user management, MFA and offboarding handled by the company. Standard for production. | Needs the company IdP and an app registration. Owner or IT must set it up. | Best for real use (SBE, production). |
| B. GitHub OAuth | Users sign in with their GitHub account. Project membership comes from a list the owner maintains (or a GitHub team, if the org uses teams). | Works with the Free plan. Users already have accounts. Simple to set up. | GitHub identity is not company identity. Offboarding depends on removing the person from the list. Team membership checks need extra scopes. | Good for a small team now. |
| C. Local users (username and password, own table) | The platform stores users and password hashes. MFA (TOTP) added later. | No external dependency. Full control. | We own password storage, reset, lockout and MFA. More code and more risk. | Not recommended. |
| D. Local dev identity (header or fixed dev user) | Only when `APP_ENV=local`. A fixed dev user with a fixed role for testing. Refused in any other environment. | Fastest for M1 testing on the laptop. | Not real authentication. Must never run outside localhost. | Use only for development, alongside A or B. |

## Recommendation

- **Now (development):** option D, behind `APP_ENV=local`, so tests can use `current_user` without a real login. Refuse to start if `APP_ENV=local` and the bind address is not 127.0.0.1.
- **Next (small team, no company IdP yet):** option B, with project membership kept in the database (D3).
- **Before SBE or production use:** option A, if the company has an identity provider. If not, option B with a written offboarding rule.

Option C is not recommended.

## Roles (proposed, to confirm)

| Role | Can do |
|---|---|
| viewer | See inventory, requests and runs for assigned projects |
| requester | Create and edit draft requests for assigned targets |
| approver | Approve or reject plans for assigned targets (cannot approve their own requests) |
| admin | Manage project membership and integration settings; no approval of own requests |

Permissions are checked by the backend on each request, using project and target from the registry (never from the browser).

## What the code will look like (after the choice)

- `api/app/auth/`: `current_user` dependency; provider adapter (dev, GitHub or OIDC).
- Planned: `api/app/domain/membership.py`, a pure rule "user may act on target T in project P with role R". **Not present in the repo at this commit** (checked: `api/app/domain/` has no such file). The project-level check that exists today is `require_project` and the `PERMISSIONS` table in `api/app/auth/rbac.py`.
- Database tables (D3): `users`, `project_memberships`, `audit_events`.
- Tests: T1-07 (no user → 401; user without membership → 404 on project routes; member whose role lacks the permission → 403), S-04 (project A user cannot read project B), separation of duties (approver cannot approve own request).

## Owner decision needed

1. Does the company have an identity provider (Microsoft Entra ID, Google Workspace, Okta or other)? If yes, who can register the app?
2. If not: is option B (GitHub accounts with a manual member list) acceptable for the small team?
3. Confirm the roles above, or list changes.
4. Who is allowed to approve SBE and production changes (names or roles, not personal data in this repo)?

Until these are answered: development continues with option D (local only), and no endpoint is exposed outside localhost.

## Known drift

- **Status code for a user outside the project (not settled in the phase files).** This design doc and the code now say 404 for a user with no membership, as `require_project` in `api/app/auth/rbac.py` (lines 172 to 175) returns, and as `api/tests/db/test_stage_c_api.py` (line 249) asserts. The same answer is given for an unknown project. A member whose role lacks the permission gets 403 (`rbac.py` line 175; `test_stage_c_api.py` line 216). `docs/design/api-contract.md` (404 row) agrees with the code.
- The phase file still says otherwise: `.claude/tasks/02-portal-form.md` line 45 (T1-07 "Unauthorised user gets 403 on every endpoint") and `.claude/tasks/TEST_PLAN.md` line 47 ("not in project gets 403"). Those files are not edited by this doc fix. The owner or Tech Lead must decide whether the test wording changes to 404 or the code changes to 403. Until then, this doc follows the code.
- `api/app/domain/membership.py` is not in the repo (see "What the code will look like").
