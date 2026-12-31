import { describe, expect, it } from "vitest";
import { checkMcpUrl } from "./mcp-url";

describe("checkMcpUrl (transport rule for the Cursor snippet)", () => {
  it.each([
    "http://127.0.0.1:8000/mcp/",
    "http://localhost:8000/mcp/",
    "http://[::1]:8000/mcp/",
    "https://sbe.example.com/mcp/",
    "https://10.0.0.5/mcp/",
  ])("accepts %s", (url) => {
    expect(checkMcpUrl(url)).toEqual({ ok: true });
  });

  it.each([
    ["http://sbe.example.com/mcp/", "Remote connections must use HTTPS"],
    ["http://10.0.0.5:8000/mcp/", "Remote connections must use HTTPS"],
    ["ftp://localhost/mcp/", "must start with https://"],
    ["https://user:secret@sbe.example.com/mcp/", "must not contain a user name"],
    ["https://sbe.example.com/mcp/?token=1", "query string"],
    ["not a url", "not a valid URL"],
  ])("refuses %s", (url, message) => {
    const result = checkMcpUrl(url);
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.reason).toContain(message);
  });
});
