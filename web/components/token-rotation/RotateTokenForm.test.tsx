import { describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";

vi.mock("../../app/platform/mcp-token/actions", () => ({ rotateMcpTokenAction: vi.fn() }));

import { RotateTokenForm } from "./RotateTokenForm";

describe("RotateTokenForm", () => {
  it("renders the current token as a password field with no value and autocomplete off", () => {
    const html = renderToStaticMarkup(<RotateTokenForm />);
    expect(html).toMatch(/<input[^>]*id="current-token"[^>]*type="password"/);
    expect(html).toContain('autoComplete="off"');
    expect(html).not.toMatch(/<input[^>]*id="current-token"[^>]*value="[^"]+"/);
  });

  it("does not show a new token before a rotation", () => {
    const html = renderToStaticMarkup(<RotateTokenForm />);
    expect(html).not.toContain("New token (read only)");
  });
});
