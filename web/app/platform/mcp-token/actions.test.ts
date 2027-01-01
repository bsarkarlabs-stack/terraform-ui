import { beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ rotateMcpToken: vi.fn() }));
const flags = vi.hoisted(() => ({ featureEnabled: vi.fn() }));

vi.mock("../../../lib/api/token-rotation", () => api);
vi.mock("../../../lib/features", () => flags);

import { rotateMcpTokenAction } from "./actions";

beforeEach(() => {
  api.rotateMcpToken.mockReset();
  flags.featureEnabled.mockReset();
  flags.featureEnabled.mockResolvedValue(true);
});

describe("rotateMcpTokenAction", () => {
  it("refuses when the token_rotation flag is off, without calling the API", async () => {
    flags.featureEnabled.mockResolvedValue(false);
    const result = await rotateMcpTokenAction({ current: "abc" });
    expect(result).toMatchObject({ ok: false, message: "Token rotation is not available." });
    expect(api.rotateMcpToken).not.toHaveBeenCalled();
  });

  it("asks for the current token before calling the API", async () => {
    const result = await rotateMcpTokenAction({ current: "   " });
    expect(result).toMatchObject({ ok: false, fields: { current: "Enter the current token." } });
    expect(api.rotateMcpToken).not.toHaveBeenCalled();
  });

  it("returns the new token once and the session-refusal flag, and sends the trimmed current token", async () => {
    api.rotateMcpToken.mockResolvedValue({ ok: true, data: { new_token: "new-value", old_agent_sessions_refused: true } });
    const result = await rotateMcpTokenAction({ current: "  old-value  " });
    expect(api.rotateMcpToken).toHaveBeenCalledWith("old-value");
    expect(result).toEqual({ ok: true, newToken: "new-value", oldSessionsRefused: true });
  });

  it("answers a 403 with the refused-token or role message, not a project message", async () => {
    api.rotateMcpToken.mockResolvedValue({ ok: false, kind: "forbidden" });
    const result = await rotateMcpTokenAction({ current: "old-value" });
    expect(result).toMatchObject({
      ok: false,
      message: "The current token was refused, or your role does not allow rotation. Check the token and try again.",
    });
  });
});
