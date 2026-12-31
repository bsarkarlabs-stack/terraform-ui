"use server";

// J02 fake sign-in for local and test runs. Server-only. The API checks the flag oidc_sign_in and the database user on
// every call; this file only carries the browser cookie.
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { API_BASE, API_TIMEOUT_MS, apiCall } from "@/lib/api/client";
import { SESSION_COOKIE, SESSION_MAX_AGE_SECONDS, sessionValueFrom } from "@/lib/session-cookie";

export async function signInAction(formData: FormData): Promise<void> {
  const login = String(formData.get("login") ?? "").trim();
  let response: Response;
  try {
    response = await fetch(`${API_BASE}/api/v1/identity-fake/local-login`, {
      method: "POST",
      headers: { "content-type": "application/json", accept: "application/json" },
      body: JSON.stringify({ login }),
      cache: "no-store",
      signal: AbortSignal.timeout(API_TIMEOUT_MS),
    });
  } catch {
    redirect("/sign-in?error=unavailable");
  }
  if (!response.ok) redirect("/sign-in?error=refused");
  const value = sessionValueFrom(response.headers.getSetCookie());
  if (!value) redirect("/sign-in?error=refused");
  (await cookies()).set(SESSION_COOKIE, value, {
    httpOnly: true,
    sameSite: "lax",
    path: "/",
    maxAge: SESSION_MAX_AGE_SECONDS,
    secure: process.env.NODE_ENV === "production",
  });
  redirect("/");
}

export async function signOutAction(): Promise<void> {
  await apiCall<void>("POST", "/api/v1/identity-fake/sign-out");
  (await cookies()).delete(SESSION_COOKIE);
  redirect("/sign-in");
}
