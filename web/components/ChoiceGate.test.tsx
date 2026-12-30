import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { ChoiceGate } from "./ChoiceGate";

const choices = [
  { name: "target", id: "t", label: "Target", value: "a", options: [{ value: "a", label: "A" }, { value: "b", label: "B" }] },
];
const render = (initialSelection?: Record<string, string>) =>
  renderToStaticMarkup(
    <ChoiceGate action="/x" formLabel="Choose" submitLabel="Show form" hidden={{ project: "p" }} choices={choices} initialSelection={initialSelection}>
      <button>SEND</button>
    </ChoiceGate>,
  );

describe("ChoiceGate (F2)", () => {
  it("shows the content while the selection is the shown one", () => {
    expect(render()).toContain("<div><button>SEND</button></div>");
  });

  it("hides the content and says why when another value is selected", () => {
    const html = render({ target: "b" });
    expect(html).toContain('<div hidden=""><button>SEND</button></div>');
    expect(html).toContain("Press &quot;Show form&quot;");
  });
});
