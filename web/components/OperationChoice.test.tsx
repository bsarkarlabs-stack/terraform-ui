import type { CSSProperties } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { OPERATION_CHOICE, OPERATION_FIELDSET, OPERATION_RADIO, OperationChoice } from "./OperationChoice";

// DEF-01 (T-C13): each Operation radio must sit beside its label. The .field rules (100% wide inputs, bold block
// labels) pushed the radios to the right edge. These tests guard the markup and the inline row styles. The rendered
// layout itself is checked in the browser acceptance run.
function render(operation: "create" | "modify") {
  return renderToStaticMarkup(<OperationChoice operation={operation} onChange={() => {}} />);
}

// React renders an inline style as "name:value;..." with camelCase names turned into dashes. A number gets "px"
// unless it is 0 or a unitless property (fontWeight).
function styleString(style: CSSProperties): string {
  return Object.entries(style as Record<string, string | number>)
    .map(([key, value]) => {
      const unit = typeof value === "number" && value !== 0 && key !== "fontWeight" ? "px" : "";
      return `${key.replace(/[A-Z]/g, (c) => `-${c.toLowerCase()}`)}:${value}${unit}`;
    })
    .join(";");
}

describe("Operation radio group layout (DEF-01)", () => {
  it("is not a .field block, so the .field input and label rules do not apply to it", () => {
    const html = render("create");
    expect(html).toMatch(/^<fieldset style="/);
    expect(html).not.toMatch(/class="field"/);
    expect(html).toContain(`style="${styleString(OPERATION_FIELDSET)}"`);
  });

  it("gives each radio its natural width, so it sits next to its label", () => {
    const radios = render("create").match(/<input[^>]*type="radio"[^>]*\/?>/g) ?? [];
    expect(radios).toHaveLength(2);
    for (const radio of radios) {
      expect(radio).toContain(`style="${styleString(OPERATION_RADIO)}"`);
    }
    expect(OPERATION_RADIO.width).toBe("auto");
    expect(OPERATION_RADIO.flex).toBe("none");
  });

  it("lays each label out as a row with the radio first and the text after it", () => {
    const labels = render("create").match(/<label[^>]*>[\s\S]*?<\/label>/g) ?? [];
    expect(labels).toHaveLength(2);
    expect(labels[0]).toContain(`style="${styleString(OPERATION_CHOICE)}"`);
    expect(labels[0]).toMatch(/<input[^>]*value="create"[^>]*\/>Create a new resource<\/label>$/);
    expect(labels[1]).toMatch(/<input[^>]*value="modify"[^>]*\/>Modify an existing resource<\/label>$/);
    expect(OPERATION_CHOICE.display).toBe("flex");
    expect(OPERATION_CHOICE.alignItems).toBe("center");
  });

  it("keeps the current operation checked", () => {
    expect(render("create")).toMatch(/<input[^>]*checked=""[^>]*value="create"/);
    expect(render("modify")).toMatch(/<input[^>]*checked=""[^>]*value="modify"/);
    expect(render("modify")).not.toMatch(/<input[^>]*checked=""[^>]*value="create"/);
  });
});
