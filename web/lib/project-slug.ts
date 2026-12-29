// The one project slug rule for the portal (Stage K, review item 9). It is the same rule the API enforces on create
// (SLUG_PATTERN in api/app/routers/project_admin_api.py): 3 to 64 characters, lowercase letters, digits and dashes,
// starting and ending with a letter or a digit. Forms, links, the onboarding wizard and the live-update route use it.
export const PROJECT_SLUG_PATTERN = /^[a-z0-9][a-z0-9-]{1,62}[a-z0-9]$/;

export function isProjectSlug(value: string | null | undefined): value is string {
  return typeof value === "string" && PROJECT_SLUG_PATTERN.test(value);
}
