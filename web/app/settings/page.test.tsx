// A01: the Settings page holds placeholder values only, so its header carries the Mock data label.
import { describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";

vi.mock("@/components/OwnerSettings", async () => await import("../../components/OwnerSettings"));
vi.mock("@/components/ui", async () => await import("../../components/ui"));
vi.mock("@/lib/owner-placeholders", async () => await import("../../lib/owner-placeholders"));

import SettingsPage from "./page";

describe("Settings page (A01)", () => {
  it("labels its placeholder values as Mock data", () => {
    const html = renderToStaticMarkup(<SettingsPage />);
    expect(html).toMatch(/<h1>Settings <span class="tag mock">Mock data<\/span><\/h1>/);
    expect(html).toContain("Placeholder: owner to confirm");
  });
});
