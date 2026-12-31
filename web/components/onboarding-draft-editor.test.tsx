import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { DRAFT_FORBIDDEN } from "../lib/onboarding";
import {
  createDraftState,
  draftReducer,
  DRAFT_CANCEL_CONFIRM,
  DRAFT_LOST,
  DRAFT_NEWER,
  DRAFT_REVOKED,
  type DraftState,
} from "../lib/onboarding-draft-state";
import { OnboardingDraftEditor, OnboardingDraftView, type DraftViewHandlers } from "./onboarding-draft-editor";

vi.mock("../app/onboarding/actions", () => ({
  saveOnboardingDraftAction: vi.fn(),
  cancelOnboardingDraftAction: vi.fn(),
  reloadOnboardingDraftAction: vi.fn(),
}));

const noop = () => undefined;
const handlers: DraftViewHandlers = {
  onEdit: noop,
  onSubmit: noop,
  onUndo: noop,
  onRetry: noop,
  onReconnect: noop,
  onUseNewer: noop,
  onCancel: noop,
};

const saved = { name: "Demo", description: "Notes", version: 2 };

function render(state: DraftState, pending = false): string {
  return renderToStaticMarkup(<OnboardingDraftView state={state} pending={pending} handlers={handlers} />);
}

describe("OnboardingDraftEditor states (T-K05)", () => {
  it("ready (a): shows the saved values, with undo disabled while the input is clean", () => {
    const html = render(createDraftState(saved));
    expect(html).toContain('aria-label="Onboarding draft"');
    expect(html).toContain('value="Demo"');
    expect(html).toContain("Undo unsaved changes");
    expect(html).toMatch(/<button[^>]*disabled=""[^>]*>Undo unsaved changes/);
    expect(html).not.toContain("Retry save");
  });

  it("edit and undo (a, e): dirty input enables undo", () => {
    const dirty = draftReducer(createDraftState(saved), { type: "edit", field: "name", value: "Typed" });
    const html = render(dirty);
    expect(html).toContain('value="Typed"');
    expect(html).not.toMatch(/<button[^>]*disabled=""[^>]*>Undo unsaved changes/);
  });

  it("stale save (a): shows the conflict message and the newer draft with its load action", () => {
    let state = draftReducer(createDraftState(saved), { type: "edit", field: "name", value: "Mine" });
    state = draftReducer(state, { type: "conflict" });
    state = draftReducer(state, { type: "reloaded", draft: { name: "Newer", description: "Notes", version: 3 } });
    const html = render(state);
    expect(html).toContain(DRAFT_NEWER);
    expect(html).toContain("Newer saved draft (version 3)");
    expect(html).toContain("Load newer draft");
    expect(html).toContain('value="Mine"');
  });

  it("lost connection (b): keeps the typed input and shows retry and reconnect", () => {
    let state = draftReducer(createDraftState(saved), { type: "edit", field: "description", value: "Offline text" });
    state = draftReducer(state, { type: "lost" });
    const html = render(state);
    expect(html).toContain(DRAFT_LOST);
    expect(html).toContain("Retry save");
    expect(html).toContain("Reconnect and reload draft");
    expect(html).toContain('value="Offline text"');
  });

  it("removed permission (c, PM decision): the typed input stays visible read-only, with no save controls", () => {
    let state = draftReducer(createDraftState(saved), { type: "edit", field: "name", value: "Mine" });
    state = draftReducer(state, { type: "revoked", message: DRAFT_REVOKED });
    const html = render(state);
    expect(html).toContain(DRAFT_REVOKED);
    expect(html).toContain("not saved");
    expect(html).toContain('value="Mine"');
    expect(html).toMatch(/<input[^>]*id="od-name"[^>]*readonly=""/i);
    expect(html).not.toContain("Save draft");
    expect(html).not.toContain("Undo unsaved changes");
    expect(html).not.toContain("Cancel draft");
    expect(html).not.toContain("Load newer draft");
    expect(html.match(/<button/g)).toBeNull();
  });

  it("cancel (review major): with unsaved input the button says it will confirm, and the input stays", () => {
    let state = draftReducer(createDraftState(saved), { type: "edit", field: "name", value: "Typed" });
    expect(render(state)).toContain(">Cancel draft<");
    state = draftReducer(state, { type: "cancel-request" });
    const html = render(state);
    expect(html).toContain(">Confirm cancel draft<");
    expect(html).toContain(DRAFT_CANCEL_CONFIRM);
    expect(html).toContain('value="Typed"');
  });

  it("saving (Kavya major): both inputs are readOnly, not disabled, and keep their values while the save is in flight", () => {
    const html = render(createDraftState(saved), true);
    expect(html).toMatch(/<input[^>]*id="od-name"[^>]*readonly=""/i);
    expect(html).toMatch(/<input[^>]*id="od-description"[^>]*readonly=""/i);
    expect(html).not.toMatch(/<input[^>]*disabled=""/);
    expect(html).toContain('value="Demo"');
    expect(html).toContain('value="Notes"');
  });

  it("saving: the form is aria-busy=true, and the save and cancel buttons stay focusable (aria-disabled, not disabled)", () => {
    const html = render(createDraftState(saved), true);
    expect(html).toMatch(/<form[^>]*aria-busy="true"/);
    expect(html).toMatch(/<button[^>]*aria-disabled="true"[^>]*>Saving…/);
    expect(html).toMatch(/<button[^>]*aria-disabled="true"[^>]*>Cancel draft</);
    expect(html).not.toMatch(/<button[^>]*disabled=""[^>]*>Saving…/);
    expect(html).not.toMatch(/<button[^>]*disabled=""[^>]*>Cancel draft</);
    // Undo and reconnect stay disabled while the save is in flight.
    expect(html).toMatch(/<button[^>]*disabled=""[^>]*>Undo unsaved changes/);
  });

  it("focus guard attributes (Kavya major): no input or the Saving button is disabled during a save. Browser focus check NOT RUN", () => {
    // No DOM library is installed (no jsdom, happy-dom or testing-library), so this asserts attributes only.
    // A Playwright keyboard run is still needed to confirm that focus stays on the Save button during a save.
    const html = render(createDraftState(saved), true);
    expect(html).not.toMatch(/<input[^>]*disabled/);
    expect(html).not.toMatch(/<button[^>]*disabled=""[^>]*>Saving…/);
  });

  it("ready: the inputs are editable when no save is in flight", () => {
    const html = render(createDraftState(saved));
    expect(html).not.toMatch(/<input[^>]*disabled=""/);
    expect(html).not.toMatch(/<input[^>]*readonly/i);
  });

  it("reconnect (d): an online reload shows the reconnect notice", () => {
    let state = draftReducer(createDraftState(saved), { type: "lost" });
    state = draftReducer(state, { type: "reloaded", draft: { ...saved } });
    const html = render(state);
    expect(html).toContain("Reconnected. The draft is up to date.");
    expect(html).not.toContain("Retry save");
  });

  it("keyboard (f): every control is a native button or input, with no custom role or tab override", () => {
    const ready = render(createDraftState(saved));
    expect(ready.match(/<button/g)?.length).toBe(3); // Save, undo, cancel
    const lost = draftReducer(createDraftState(saved), { type: "lost" });
    const lostHtml = render(lost);
    expect(lostHtml.match(/<button/g)?.length).toBe(5); // adds retry and reconnect
    for (const html of [ready, lostHtml]) {
      expect(html).not.toMatch(/tabindex="-1"/);
      expect(html).not.toMatch(/role="button"/);
    }
  });

  it("pending: the save button reads Saving and is aria-disabled (the busy ref blocks the second submit)", () => {
    const html = render(createDraftState(saved), true);
    expect(html).toContain("Saving…");
    expect(html).toMatch(/<button[^>]*aria-disabled="true"[^>]*>Saving…/);
  });

  it("ready: the form is not aria-busy when no save is in flight", () => {
    const html = render(createDraftState(saved));
    expect(html).toMatch(/<form[^>]*aria-busy="false"/);
  });

  it("field errors are tied to their inputs with aria-invalid and an error id", () => {
    const state = { ...createDraftState(saved), errors: { name: "Enter a name of up to 120 characters." } };
    const html = render(state);
    expect(html).toContain('id="od-name-error"');
    expect(html).toContain('aria-invalid="true"');
    expect(html).toContain('aria-describedby="od-name-error"');
  });

  it("a view without the role keeps the explicit refusal and never shows the draft (no editor rendered)", () => {
    const html = renderToStaticMarkup(
      <OnboardingDraftEditor slug="demo" initial={saved} canEdit={false} />,
    );
    expect(html).toContain(DRAFT_FORBIDDEN);
    expect(html).toContain("Demo");
    expect(html).not.toContain('aria-label="Onboarding draft"');
  });
});
