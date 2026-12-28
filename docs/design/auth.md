# Design: login and project membership for the portal and API (D2)

Status: options only. No code yet. Waiting for the owner's choice (see "Owner decision needed").
Scope: who can sign in, and which projects and targets a signed-in user may use.
Related: test IDs T1-07 (403 on every endpoint for unauthorised users), S-04 (tenant isolation), TEST_PLAN.md section 5.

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
- `api/app/domain/membership.py`: pure rule "user may act on target T in project P with role R".
- Database tables (D3): `users`, `project_memberships`, `audit_events`.
- Tests: T1-07 (no user → 401; user without membership → 403 on every endpoint), S-04 (project A user cannot read project B), separation of duties (approver cannot approve own request).

## Owner decision needed

1. Does the company have an identity provider (Microsoft Entra ID, Google Workspace, Okta or other)? If yes, who can register the app?
2. If not: is option B (GitHub accounts with a manual member list) acceptable for the small team?
3. Confirm the roles above, or list changes.
4. Who is allowed to approve SBE and production changes (names or roles, not personal data in this repo)?

Until these are answered: development continues with option D (local only), and no endpoint is exposed outside localhost.
