import { describe, expect, it } from "vitest";
import { DRAFT_CONFLICT, DRAFT_FORBIDDEN } from "./onboarding";
import {
  createDraftState,
  draftReducer,
  DRAFT_CANCEL_CONFIRM,
  DRAFT_LOST,
  DRAFT_NEWER,
  DRAFT_REVOKED,
  DRAFT_SAVED_NEWER_INPUT,
  DRAFT_UNAVAILABLE,
  isDraftDirty,
  needsCancelConfirmation,
  saveFailureEvent,
  type DraftState,
} from "./onboarding-draft-state";

const saved = { name: "Demo", description: "Notes", version: 2 };
const start = () => createDraftState(saved);

describe("draft state: ready and edit (K05 a)", () => {
  it("starts clean with the saved values and no message", () => {
    const state = start();
    expect(state.fields).toEqual({ name: "Demo", description: "Notes" });
    expect(isDraftDirty(state)).toBe(false);
    expect(state.connection).toBe("online");
    expect(state.access).toBe("editable");
  });

  it("marks unsaved input as dirty and clears the error of the edited field only", () => {
    let state: DraftState = { ...start(), errors: { name: "Enter a name", description: "Too long" } };
    state = draftReducer(state, { type: "edit", field: "name", value: "Draft" });
    expect(isDraftDirty(state)).toBe(true);
    expect(state.errors).toEqual({ description: "Too long" });
  });
});

describe("draft state: saving while the user keeps typing (review blocker)", () => {
  it("keeps keystrokes typed after the save started, and shows a notice instead of replacing them", () => {
    // Exact sequence: the user saves "Demo2", types more while the save is in flight, then the save answers.
    let state = draftReducer(start(), { type: "edit", field: "name", value: "Demo2" });
    const submitted = { name: "Demo2", description: "Notes" };
    state = draftReducer(state, { type: "edit", field: "name", value: "Demo2x" });
    state = draftReducer(state, { type: "saved", draft: { name: "Demo2", description: "Notes", version: 3 }, submitted });
    expect(state.fields.name).toBe("Demo2x");
    expect(state.saved).toEqual({ name: "Demo2", description: "Notes", version: 3 });
    expect(state.notice).toBe(DRAFT_SAVED_NEWER_INPUT);
    expect(isDraftDirty(state)).toBe(true);
  });

  it("replaces the input with the server draft when nothing changed since the send", () => {
    let state = draftReducer(start(), { type: "edit", field: "name", value: "Demo2" });
    state = draftReducer(state, {
      type: "saved",
      draft: { name: "Demo2", description: "Notes", version: 3 },
      submitted: { name: "Demo2", description: "Notes" },
    });
    expect(state.fields).toEqual({ name: "Demo2", description: "Notes" });
    expect(state.notice).toBe("Draft saved.");
    expect(isDraftDirty(state)).toBe(false);
  });
});

describe("draft state: stale save (K05 a)", () => {
  it("keeps the unsaved input, shows the conflict message and does not overwrite", () => {
    let state = draftReducer(start(), { type: "edit", field: "name", value: "My edit" });
    state = draftReducer(state, saveFailureEvent(DRAFT_CONFLICT, {}));
    expect(state.message).toBe(DRAFT_CONFLICT);
    expect(state.fields.name).toBe("My edit");
    expect(state.saved.version).toBe(2);
  });

  it("shows the newer saved draft beside the input when it differs, and loads it only on request", () => {
    let state = draftReducer(start(), { type: "edit", field: "name", value: "My edit" });
    state = draftReducer(state, saveFailureEvent(DRAFT_CONFLICT, {}));
    state = draftReducer(state, { type: "reloaded", draft: { name: "Newer", description: "Other", version: 3 } });
    expect(state.newer).toEqual({ name: "Newer", description: "Other", version: 3 });
    expect(state.fields.name).toBe("My edit");
    expect(state.message).toBe(DRAFT_NEWER);

    state = draftReducer(state, { type: "use-newer" });
    expect(state.fields).toEqual({ name: "Newer", description: "Other" });
    expect(state.saved.version).toBe(3);
    expect(state.newer).toBeNull();
  });

  it("says the unsaved input was replaced when the newer draft is loaded over it", () => {
    let state = draftReducer(start(), { type: "edit", field: "name", value: "My edit" });
    state = draftReducer(state, { type: "reloaded", draft: { name: "Newer", description: "Other", version: 3 } });
    state = draftReducer(state, { type: "use-newer" });
    expect(state.notice).toBe("Loaded the newer saved draft. Your unsaved input was replaced.");
  });

  it("does not claim input was replaced when the editor was clean", () => {
    // Dirty input, reconnect offers a newer draft, then undo makes the editor clean before the user loads it.
    let state = draftReducer(start(), { type: "edit", field: "name", value: "Again" });
    state = draftReducer(state, { type: "reloaded", draft: { name: "Newer", description: "Other", version: 3 } });
    state = draftReducer(state, { type: "undo" });
    expect(isDraftDirty(state)).toBe(false);
    state = draftReducer(state, { type: "use-newer" });
    expect(state.notice).toBe("Loaded the newer saved draft.");
    expect(state.fields).toEqual({ name: "Newer", description: "Other" });
  });

  it("replaces a clean editor with the newer draft without asking", () => {
    const state = draftReducer(start(), { type: "reloaded", draft: { name: "Newer", description: "", version: 3 } });
    expect(state.fields).toEqual({ name: "Newer", description: "" });
    expect(state.newer).toBeNull();
    expect(state.notice).toBe("Reconnected. The draft was reloaded.");
  });
});

describe("draft state: lost connection with retry (K05 b)", () => {
  it("keeps the unsaved input exactly as typed and marks the connection lost", () => {
    let state = draftReducer(start(), { type: "edit", field: "description", value: "Typed while offline" });
    state = draftReducer(state, { type: "lost" });
    expect(state.connection).toBe("lost");
    expect(state.message).toBe(DRAFT_LOST);
    expect(state.fields).toEqual({ name: "Demo", description: "Typed while offline" });
  });

  it("returns to online after a successful save and clears the lost message", () => {
    let state = draftReducer(start(), { type: "lost" });
    state = draftReducer(state, {
      type: "saved",
      draft: { name: "Demo", description: "Notes", version: 3 },
      submitted: { name: "Demo", description: "Notes" },
    });
    expect(state.connection).toBe("online");
    expect(state.message).toBeNull();
    expect(state.saved.version).toBe(3);
  });

  it("maps the unavailable message from the save action to the lost state", () => {
    expect(saveFailureEvent(DRAFT_UNAVAILABLE, {})).toEqual({ type: "lost" });
  });
});

describe("draft state: removed permission (K05 c, PM decision)", () => {
  it("refuses the save, keeps the typed input visible read-only and says it was not saved", () => {
    let state = draftReducer(start(), { type: "edit", field: "name", value: "Typed" });
    state = draftReducer(state, saveFailureEvent(DRAFT_FORBIDDEN, {}));
    expect(state.access).toBe("revoked");
    expect(state.message).toBe(DRAFT_REVOKED);
    expect(state.message).toContain("read-only");
    expect(state.message).toContain("not saved");
    expect(state.fields).toEqual({ name: "Typed", description: "Notes" });
    expect(state.newer).toBeNull();
  });

  it("ignores later edits, undo and cancel requests once revoked", () => {
    let state = draftReducer(start(), { type: "edit", field: "name", value: "Typed" });
    state = draftReducer(state, { type: "revoked", message: DRAFT_REVOKED });
    expect(draftReducer(state, { type: "edit", field: "name", value: "x" }).fields.name).toBe("Typed");
    expect(draftReducer(state, { type: "undo" }).fields.name).toBe("Typed");
    expect(draftReducer(state, { type: "cancel-request" }).confirmCancel).toBe(false);
    expect(needsCancelConfirmation(state)).toBe(false);
  });

  it("stays revoked on reconnect and does not load the server draft", () => {
    let state = draftReducer(start(), { type: "revoked", message: DRAFT_REVOKED });
    state = draftReducer(state, { type: "reloaded", draft: { name: "Server", description: "New", version: 5 } });
    expect(state.access).toBe("revoked");
    expect(state.fields).toEqual({ name: "Demo", description: "Notes" });
    expect(state.newer).toBeNull();
  });
});

describe("draft state: reconnect reloads the draft (K05 d)", () => {
  it("keeps unsaved input and offers the newer draft instead of overwriting", () => {
    let state = draftReducer(start(), { type: "edit", field: "name", value: "Unsaved" });
    state = draftReducer(state, { type: "lost" });
    state = draftReducer(state, { type: "reloaded", draft: { name: "Server", description: "Notes", version: 4 } });
    expect(state.connection).toBe("online");
    expect(state.fields.name).toBe("Unsaved");
    expect(state.newer?.version).toBe(4);
    expect(state.notice).toBe("Reconnected. Your unsaved input is kept.");
  });

  it("reports up to date when the reloaded draft matches the saved copy", () => {
    const state = draftReducer(start(), { type: "reloaded", draft: { ...saved } });
    expect(state.notice).toBe("Reconnected. The draft is up to date.");
    expect(state.newer).toBeNull();
  });

  it("maps a 403 on reload or save to a removed permission and a network failure to lost", () => {
    expect(saveFailureEvent(DRAFT_FORBIDDEN, {})).toEqual({ type: "revoked", message: DRAFT_REVOKED });
    expect(saveFailureEvent(DRAFT_UNAVAILABLE, {})).toEqual({ type: "lost" });
  });
});

describe("draft state: undo of unsaved input (K05 e)", () => {
  it("returns the fields to the last saved value and clears errors", () => {
    let state = draftReducer(start(), { type: "edit", field: "name", value: "" });
    state = { ...state, errors: { name: "Enter a name of up to 120 characters." } };
    state = draftReducer(state, { type: "undo" });
    expect(state.fields).toEqual({ name: "Demo", description: "Notes" });
    expect(state.errors).toEqual({});
    expect(isDraftDirty(state)).toBe(false);
  });

  it("returns to the saved copy after a save, not to the value before the save", () => {
    let state = draftReducer(start(), { type: "edit", field: "name", value: "Saved name" });
    state = draftReducer(state, {
      type: "saved",
      draft: { name: "Saved name", description: "Notes", version: 3 },
      submitted: { name: "Saved name", description: "Notes" },
    });
    state = draftReducer(state, { type: "edit", field: "name", value: "Later typing" });
    state = draftReducer(state, { type: "undo" });
    expect(state.fields.name).toBe("Saved name");
  });
});

describe("draft state: cancel asks again before discarding unsaved input (review major)", () => {
  it("a first cancel with unsaved input keeps the input and asks for confirmation", () => {
    let state = draftReducer(start(), { type: "edit", field: "name", value: "Typed" });
    expect(needsCancelConfirmation(state)).toBe(true);
    state = draftReducer(state, { type: "cancel-request" });
    expect(state.confirmCancel).toBe(true);
    expect(state.fields.name).toBe("Typed");
    expect(state.message).toBe(DRAFT_CANCEL_CONFIRM);
    expect(needsCancelConfirmation(state)).toBe(false);
  });

  it("editing after the question withdraws the confirmation", () => {
    let state = draftReducer(start(), { type: "edit", field: "name", value: "Typed" });
    state = draftReducer(state, { type: "cancel-request" });
    state = draftReducer(state, { type: "edit", field: "name", value: "Typed more" });
    expect(state.confirmCancel).toBe(false);
    expect(needsCancelConfirmation(state)).toBe(true);
  });

  it("a clean editor needs no confirmation and a cancel request changes nothing", () => {
    const state = start();
    expect(needsCancelConfirmation(state)).toBe(false);
    expect(draftReducer(state, { type: "cancel-request" })).toBe(state);
  });

  it("the confirmed cancel restores the page-load values, version 0 and leaves the project unchanged", () => {
    let state = draftReducer(start(), { type: "edit", field: "name", value: "Typed" });
    state = draftReducer(state, { type: "cancel-request" });
    state = draftReducer(state, { type: "cancelled", project: { name: "Project", description: "Desc" } });
    expect(state.fields).toEqual({ name: "Project", description: "Desc" });
    expect(state.saved.version).toBe(0);
    expect(state.confirmCancel).toBe(false);
    expect(state.notice).toBe("Draft cancelled. The project was not changed.");
  });
});

describe("draft state: refusals", () => {
  it("a refusal keeps the input and shows the field errors", () => {
    const state = draftReducer(start(), {
      type: "refused",
      message: "Fix the highlighted fields.",
      fields: { name: "Enter a name of up to 120 characters." },
    });
    expect(state.fields.name).toBe("Demo");
    expect(state.errors.name).toBeTruthy();
  });
});
