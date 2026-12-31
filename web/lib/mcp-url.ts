// Transport rule for the MCP address (step 7). Plain HTTP is allowed only for this machine (localhost, 127.0.0.1, [::1]).
// Any other host must use HTTPS, because the bearer token and the session credential travel in the request headers.
// Pure: no I/O, so it is unit-tested directly. The API enforces its own host checks; this only guards the snippet.

const LOOPBACK_HOSTS = new Set(["localhost", "127.0.0.1", "[::1]"]);

export type McpUrlCheck = { ok: true } | { ok: false; reason: string };

export function checkMcpUrl(raw: string): McpUrlCheck {
  let url: URL;
  try {
    url = new URL(raw);
  } catch {
    return { ok: false, reason: "The MCP address is not a valid URL. Set SBE_MCP_PUBLIC_URL in this installation's .env." };
  }
  if (url.username || url.password) {
    return { ok: false, reason: "The MCP address must not contain a user name or password." };
  }
  if (url.search || url.hash) {
    return { ok: false, reason: "The MCP address must not contain a query string or fragment." };
  }
  if (url.protocol === "https:") return { ok: true };
  if (url.protocol === "http:" && LOOPBACK_HOSTS.has(url.hostname)) return { ok: true };
  if (url.protocol === "http:") {
    return {
      ok: false,
      reason:
        "Remote connections must use HTTPS. Put this installation behind an HTTPS address and set SBE_MCP_PUBLIC_URL to it. Plain HTTP works only on this machine.",
    };
  }
  return { ok: false, reason: "The MCP address must start with https:// (or http:// on this machine)." };
}
