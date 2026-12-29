// Owner-level facts that the owner has not confirmed yet (DEV-15). Every value here is a placeholder.
//
// Source of the values:
// - The platform API route for these facts is being added by dev-14 (branch dev-14/owner-placeholder-config). It is
//   NOT on this branch's base, so there is no API call here yet.
// - FALLBACK: until that route exists, the values come from OWNER_PLACEHOLDER_FIXTURE below. The page shows the
//   fixture, and the Settings page says so. When the route lands, replace loadOwnerPlaceholders() with an apiGet call
//   and keep the same type.
// - The fixture holds no real names, GitHub usernames, organisation names or IdP names. Every text is a marker.
//
// Rules:
// - Each value is shown with the badge "Placeholder: owner to confirm" (see components/OwnerSettings.tsx).
// - No network call to GitHub, AWS, Cursor or any identity provider. Company SSO is deferred: no login is offered.

export const PLACEHOLDER_BADGE = "Placeholder: owner to confirm";

// The approver list must hold at least this many names (owner rule for approvals).
export const MIN_APPROVERS = 2;

export type OwnerMember = {
  login: string; // a GitHub login placeholder
  role: string; // a platform role placeholder, for example "admin" or "member"
};

export type OwnerPlaceholders = {
  idpName: string;
  teamRoster: string[];
  githubLogins: string[];
  membership: OwnerMember[];
  approvers: string[];
  automationRepository: string;
};

// Fixture used until the API route exists. Values are markers, not real identities.
export const OWNER_PLACEHOLDER_FIXTURE: OwnerPlaceholders = {
  idpName: "placeholder-idp",
  teamRoster: ["placeholder-team-a", "placeholder-team-b"],
  githubLogins: ["placeholder-github-user-1", "placeholder-github-user-2"],
  membership: [
    { login: "placeholder-github-user-1", role: "admin" },
    { login: "placeholder-github-user-2", role: "member" },
  ],
  approvers: ["placeholder-approver-1", "placeholder-approver-2"],
  automationRepository: "placeholder-automation-repo",
};

export type OwnerPlaceholderSource = "fixture";

export type OwnerPlaceholderLoad = {
  source: OwnerPlaceholderSource;
  values: OwnerPlaceholders;
};

// Returns the placeholder values and where they came from. The source is shown on the page, so the fallback is never
// silent. It returns a copy, so a caller cannot change the fixture.
export function loadOwnerPlaceholders(): OwnerPlaceholderLoad {
  return {
    source: "fixture",
    values: {
      ...OWNER_PLACEHOLDER_FIXTURE,
      teamRoster: [...OWNER_PLACEHOLDER_FIXTURE.teamRoster],
      githubLogins: [...OWNER_PLACEHOLDER_FIXTURE.githubLogins],
      membership: OWNER_PLACEHOLDER_FIXTURE.membership.map((m) => ({ ...m })),
      approvers: [...OWNER_PLACEHOLDER_FIXTURE.approvers],
    },
  };
}

// The approver warning text, or null when the list holds the minimum. Used by the page and by the tests.
export function approverWarning(approvers: string[]): string | null {
  if (approvers.length >= MIN_APPROVERS) return null;
  const listed = approvers.length === 0 ? "none listed" : `${approvers.length} listed`;
  return `At least ${MIN_APPROVERS} approvers are required; ${listed}. Owner to confirm.`;
}
