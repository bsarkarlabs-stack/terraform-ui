import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { SourcePicker } from "./SourceOverview";

describe("SourcePicker", () => {
  it("lists only registry names, with Not linked as the default choice and Optional on the label", () => {
    const html = renderToStaticMarkup(<SourcePicker names={["dummy-tf"]} value="" onChange={() => {}} />);
    expect(html).toContain("Local source (Optional)");
    expect(html).toContain(">Not linked<");
    expect(html).toContain(">dummy-tf<");
    expect(html).not.toMatch(/\/srv\/|\\\\|C:/);
  });

  it("says it is loading until the names arrive", () => {
    const html = renderToStaticMarkup(<SourcePicker names={null} value="" onChange={() => {}} />);
    expect(html).toContain("Loading local sources");
  });
});
