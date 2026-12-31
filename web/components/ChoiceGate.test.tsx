import { afterEach, describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { ChoiceGate, requestFocusAfterShow, takeFocusRequest } from "./ChoiceGate";

// A minimal sessionStorage, the only browser API the focus request uses (no DOM environment in this test run).
function stubSessionStorage(): Map<string, string> {
  const store = new Map<string, string>();
  vi.stubGlobal("window", {
    sessionStorage: {
      getItem: (key: string) => store.get(key) ?? null,
      setItem: (key: string, value: string) => void store.set(key, value),
      removeItem: (key: string) => void store.delete(key),
    },
  });
  return store;
}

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

  it("shows the content again when the selection returns to the shown value", () => {
    expect(render({ target: "a" })).toContain("<div><button>SEND</button></div>");
  });
});

describe("ChoiceGate focus after Show form (A03)", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("hands focus to the first field of the page that a changed choice loads, once", () => {
    stubSessionStorage();
    requestFocusAfterShow("Choose target and resource type", 1_000);
    expect(takeFocusRequest("Choose target and resource type", 2_000)).toBe(true);
    expect(takeFocusRequest("Choose target and resource type", 2_000)).toBe(false);
  });

  it("ignores a request for another form and clears it", () => {
    stubSessionStorage();
    requestFocusAfterShow("Choose target and resource type", 1_000);
    expect(takeFocusRequest("Choose a subnet", 1_500)).toBe(false);
    expect(takeFocusRequest("Choose target and resource type", 1_500)).toBe(false);
  });

  it("drops a request that is older than 15 seconds", () => {
    stubSessionStorage();
    requestFocusAfterShow("Choose target and resource type", 1_000);
    expect(takeFocusRequest("Choose target and resource type", 17_000)).toBe(false);
  });

  it("does nothing without a browser window (server render)", () => {
    expect(takeFocusRequest("Choose target and resource type")).toBe(false);
  });

  it("does not throw when storage is blocked", () => {
    vi.stubGlobal("window", {
      sessionStorage: {
        getItem: () => {
          throw new Error("blocked");
        },
        setItem: () => {
          throw new Error("blocked");
        },
        removeItem: () => undefined,
      },
    });
    expect(() => requestFocusAfterShow("Choose target and resource type")).not.toThrow();
    expect(takeFocusRequest("Choose target and resource type")).toBe(false);
  });
});
