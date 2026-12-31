import { describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";

// The saved connection references list shows each reference with its value marked as redacted (I03). Only the reference
// name is rendered; the server action module is not needed for a static render.
vi.mock("./actions", () => ({
  retryConnectionAction: vi.fn(),
  saveConnectionAction: vi.fn(),
  testConnectionAction: vi.fn(),
}));

vi.mock("@/components/FormState", () => ({
  Notice: () => null,
  useSubmit: () => ({ pending: false, message: null, success: false, run: vi.fn() }),
}));

import { ConnectionTests } from "./ConnectionTests";

describe("connection references list", () => {
  it("shows the reference name and a redacted value marker for each saved reference", () => {
    const html = renderToStaticMarkup(
      <ConnectionTests
        slug="demo"
        initial={[{ kind: "git", label: "repo-main", reference: "git-token-ref" }]}
      />,
    );
    expect(html).toContain("git repo-main: <code>git-token-ref</code>");
    expect(html).toContain('aria-label="Value redacted"');
    expect(html).toContain("reference only, value redacted");
  });

  it("renders no redacted row when there are no saved references", () => {
    const html = renderToStaticMarkup(<ConnectionTests slug="demo" initial={[]} />);
    expect(html).not.toContain('aria-label="Value redacted"');
  });
});
