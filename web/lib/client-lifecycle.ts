// Pure checks for the client lifecycle forms (J02). The API checks the same rules on every call; these only give the
// user the message before a round trip. No secret or account number is accepted in any field.

export const SLUG_PATTERN = /^[a-z0-9][a-z0-9-]{1,62}[a-z0-9]$/;
export const LOGIN_PATTERN = /^[A-Za-z0-9._-]{1,64}$/;
const ACCOUNT_ID = /\b\d{12}\b/;
const ARN = /arn:aws/i;

export type ProvisionInput = { slug: string; name: string; adminLogin: string };

export function provisionFieldErrors(input: ProvisionInput): Record<string, string> {
  const errors: Record<string, string> = {};
  if (!SLUG_PATTERN.test(input.slug)) {
    errors.slug = "Use 3 to 64 lowercase letters, digits and hyphens, starting and ending with a letter or digit.";
  }
  const name = input.name.trim();
  if (name === "" || name.length > 120) errors.name = "Enter a name of 1 to 120 characters.";
  else if (ACCOUNT_ID.test(name) || ARN.test(name)) errors.name = "Do not use an account number or ARN in the name.";
  if (!LOGIN_PATTERN.test(input.adminLogin)) {
    errors.adminLogin = "Use the login of an active user: letters, digits, dots, underscores and hyphens, 64 characters at most.";
  }
  return errors;
}

export function offboardFieldError(slug: string, confirmSlug: string): string | null {
  if (!SLUG_PATTERN.test(slug)) return "Enter the slug of the project to archive.";
  if (confirmSlug.trim() !== slug.trim()) return "Type the project slug again to confirm. It must match exactly.";
  return null;
}

export const PLATFORM_ADMIN_ONLY = "Only a platform administrator can do this.";
