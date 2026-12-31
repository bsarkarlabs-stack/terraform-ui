// J02 portal session cookie. Server-only: the browser holds the cookie, and the server forwards only this one cookie
// to the API. The API reads the session and checks the user in the database on every call.
import { cookies } from "next/headers";

export const SESSION_COOKIE = "sbe_session";
export const SESSION_MAX_AGE_SECONDS = 8 * 60 * 60;

export async function sessionCookieHeaders(): Promise<Record<string, string>> {
  try {
    const value = (await cookies()).get(SESSION_COOKIE)?.value;
    return value ? { cookie: `${SESSION_COOKIE}=${value}` } : {};
  } catch {
    // Outside a request (a unit test or a build step) there is no session to forward.
    return {};
  }
}

// The session value from the API's Set-Cookie headers, or null when the API did not set one.
export function sessionValueFrom(setCookies: string[]): string | null {
  const line = setCookies.find((item) => item.startsWith(`${SESSION_COOKIE}=`));
  if (!line) return null;
  const value = line.slice(SESSION_COOKIE.length + 1).split(";")[0];
  return value ? value : null;
}
