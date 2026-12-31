// J02 portal session cookie names and the helper that reads the API's Set-Cookie. Pure: no next/headers import here,
// so client bundles that reach this file stay clean. Server actions own the cookie store (app/sign-in/actions.ts).
export const SESSION_COOKIE = "sbe_session";
export const SESSION_MAX_AGE_SECONDS = 8 * 60 * 60;

// The session value from the API's Set-Cookie headers, or null when the API did not set one.
export function sessionValueFrom(setCookies: string[]): string | null {
  const line = setCookies.find((item) => item.startsWith(`${SESSION_COOKIE}=`));
  if (!line) return null;
  const value = line.slice(SESSION_COOKIE.length + 1).split(";")[0];
  return value ? value : null;
}
