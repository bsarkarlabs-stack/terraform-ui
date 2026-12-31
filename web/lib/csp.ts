// Content Security Policy for the web app (I01-B, T-SI-15). proxy.ts applies it to every page and route response.
//
// Nonce plan
// - proxy.ts creates one nonce per request: 16 random bytes from crypto.getRandomValues, base64 encoded. The nonce goes
//   into the Content-Security-Policy response header and into the request headers (Content-Security-Policy and
//   x-nonce). Next.js reads the nonce from the request's script-src and puts it on the scripts and styles it emits
//   itself: the bootstrap script, the RSC payload and the page chunks. Pages need no nonce plumbing.
// - A static shell cannot carry a nonce. Next prerenders it at build time without a request, so its <script> tags are
//   fixed HTML. The root layout (app/layout.tsx) therefore awaits connection() and exports instant = false, which makes
//   every request render the whole tree. Without that, the chunk tags of the shell arrive with no nonce and Chromium
//   blocks them (defect on d2483f6: 10 of 23 script tags had no nonce, React never booted).
// - script-src: 'self' 'nonce-N' 'strict-dynamic'. There is no 'unsafe-inline'. With 'strict-dynamic' a browser ignores
//   'self' and host sources, and trusts the chunks that a nonced bootstrap script loads.
// - style-src: 'self' 'nonce-N' allows <style> elements that carry the nonce. No 'unsafe-inline' for style elements.
// - The exact style exception is style-src-attr 'unsafe-inline'. The pages set style="..." attributes (32 style={{}}
//   props, most with values computed per render). An attribute cannot carry a nonce or a hash, so the browser needs this
//   to render them. It allows style attributes only: no <style> element, no stylesheet link from outside, no script.
//   Writes made by React through element.style are not checked by CSP at all. The residual risk is CSS-only text
//   injected into an attribute. Removal path: move the style props to classes. That is a page change, not done here.
// - 'unsafe-eval' is not in production. React uses eval only in development, to rebuild server stacks for debugging.
//   Next.js and React production builds do not use eval. In development the policy adds 'unsafe-eval' and ws: for the
//   hot-reload socket, and nothing else differs.
// - connect-src 'self': every browser call is same origin. Live updates are an EventSource on /api/events (see
//   components/LiveUpdates.tsx), server actions are POSTs to the page, and the GET forms go to the same paths.
//   API_BASE (lib/api/client.ts) is read on the server only, so the browser never calls the platform API.
// - form-action 'self' for the same reason. img-src and font-src are 'self': the app loads no external image or font.
// - frame-ancestors 'none' stops framing. X-Frame-Options DENY stays for browsers that ignore frame-ancestors.
// - upgrade-insecure-requests is left out on purpose. The local stack runs on plain http://127.0.0.1 and localhost, and
//   the directive would turn every subresource request into https, which that stack does not serve.

export const CSP_HEADER = "Content-Security-Policy";
export const NONCE_REQUEST_HEADER = "x-nonce";

// The static build assets under /_next/static are not documents, so the policy only needs to forbid everything.
export const STATIC_ASSET_CSP = "default-src 'none'; frame-ancestors 'none'";

// 16 bytes in base64 are 22 characters and two padding signs.
const NONCE_PATTERN = /^[A-Za-z0-9+/]{22}==$/;

// A base64 string of 16 random bytes. A new value for each request: the same nonce must never serve two responses.
export function createNonce(): string {
  const bytes = new Uint8Array(16);
  crypto.getRandomValues(bytes);
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary);
}

export type CspOptions = { nonce: string; development: boolean };

// The full header value as one line. Throws when the nonce is not a base64 value, so a bad value cannot reach a header.
export function buildContentSecurityPolicy({ nonce, development }: CspOptions): string {
  if (!NONCE_PATTERN.test(nonce)) throw new Error("CSP nonce must be a base64 value of 16 bytes");
  const scriptSources = ["'self'", `'nonce-${nonce}'`, "'strict-dynamic'"];
  if (development) scriptSources.push("'unsafe-eval'");
  const connectSources = development ? "'self' ws:" : "'self'";
  const directives: string[] = [
    "default-src 'self'",
    `script-src ${scriptSources.join(" ")}`,
    `style-src 'self' 'nonce-${nonce}'`,
    "style-src-attr 'unsafe-inline'",
    "img-src 'self'",
    "font-src 'self'",
    `connect-src ${connectSources}`,
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
  ];
  return directives.join("; ");
}

export function isDevelopmentBuild(): boolean {
  return process.env.NODE_ENV === "development";
}

// How the policy is delivered. "enforce" (the default, and what any unknown value gives) sends Content-Security-Policy, so
// the browser blocks what the policy forbids. "report-only" sends Content-Security-Policy-Report-Only: the browser reports
// violations and still runs them. Use it only to diagnose a local page, never for a shared or production environment.
export const CSP_REPORT_ONLY_HEADER = "Content-Security-Policy-Report-Only";
export type CspMode = "enforce" | "report-only";

// Reads WEB_CSP_MODE. Anything other than the exact word "report-only" is enforce, so a typo can never weaken the policy.
export function cspModeFromEnv(value: string | undefined): CspMode {
  return value === "report-only" ? "report-only" : "enforce";
}

export function cspHeaderFor(mode: CspMode): string {
  return mode === "report-only" ? CSP_REPORT_ONLY_HEADER : CSP_HEADER;
}
