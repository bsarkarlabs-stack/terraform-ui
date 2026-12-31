import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { ConnectionRefsPanel } from "./ConnectionRefsPanel";

vi.mock("@/components/FormState", () => ({
  Notice: () => null,
  useSubmit: () => ({ pending: false, message: null, success: false, run: vi.fn() }),
}));

vi.mock("@/app/accounts/actions", () => ({
  saveConnectionAction: vi.fn(),
  testConnectionAction: vi.fn(),
  retryConnectionAction: vi.fn(),
}));

describe("ConnectionRefsPanel", () => {
  it("shows the save form and each saved reference name, never a value", () => {
    const html = renderToStaticMarkup(
      <ConnectionRefsPanel
        slug="client-alpha"
        initial={[{ kind: "git", label: "main-repo", reference: "ref/git-main" }]}
      />,
    );
    expect(html).toContain("Save connection reference");
    expect(html).toContain("main-repo");
    expect(html).toContain("ref/git-main");
    expect(html).toContain("Only a reference name is stored");
  });

  it("shows an empty list without an error when nothing is saved", () => {
    const html = renderToStaticMarkup(<ConnectionRefsPanel slug="client-alpha" initial={[]} />);
    expect(html).toContain("Save connection reference");
    expect(html).not.toContain("Test</button>");
  });
});
