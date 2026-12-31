// Onboarding draft editor state (K05): pure reducer, no React and no API calls, so every state can be unit tested.
// The API stays the authority for role and version. This module only decides what the page shows after each answer.
//
// States: ready (saved and unsaved input), stale (a newer saved draft exists), lost (connection down, input kept),
// revoked (the role was removed: the typed values stay visible read-only and are not saved), reconnect (reload merges
// without overwriting unsaved input), undo (unsaved input goes back to the last saved value), cancel (asks again when
// unsaved input would be discarded).
import { DRAFT_CONFLICT, DRAFT_FORBIDDEN } from "./onboarding";

export const DRAFT_UNAVAILABLE = "The draft could not be saved. Try again in a moment.";
export const DRAFT_LOST = "Connection lost. Your unsaved input is still on this page. Retry the save or reconnect.";
export const DRAFT_REVOKED =
  "Your project admin role was removed, so this draft is read-only. The values shown are the ones you had on this page. " +
  "Your unsaved input was not saved.";
export const DRAFT_NEWER = "A newer saved draft exists. Your unsaved input is kept until you choose to load the newer draft.";
export const DRAFT_CANCEL_CONFIRM =
  "Cancel discards the saved draft and your unsaved input. Select Confirm cancel draft to discard them, or keep editing.";
export const DRAFT_SAVED_NEWER_INPUT =
  "Draft saved. Your edits made while saving were kept and are still unsaved. Save again to keep them.";

export type DraftFields = { name: string; description: string };
export type DraftSnapshot = DraftFields & { version: number };

export type DraftState = {
  access: "editable" | "revoked";
  connection: "online" | "lost";
  fields: DraftFields;
  // The last saved draft. Undo goes back to these values and saves send its version.
  saved: DraftSnapshot;
  // A newer saved draft the server reported. It is shown, not loaded, so unsaved input is never overwritten silently.
  newer: DraftSnapshot | null;
  // True after the first cancel click while unsaved input exists. The second click discards it.
  confirmCancel: boolean;
  errors: Record<string, string>;
  message: string | null;
  notice: string | null;
};

export type DraftEvent =
  | { type: "edit"; field: keyof DraftFields; value: string }
  | { type: "undo" }
  // `submitted` is the input that was sent with the save. Input typed after that is kept and never replaced.
  | { type: "saved"; draft: DraftSnapshot; submitted: DraftFields }
  | { type: "refused"; message: string; fields: Record<string, string> }
  | { type: "conflict" }
  | { type: "lost" }
  | { type: "revoked"; message: string }
  | { type: "reloaded"; draft: DraftSnapshot }
  | { type: "use-newer" }
  | { type: "cancel-request" }
  | { type: "cancelled"; project: DraftFields };

export function createDraftState(initial: DraftSnapshot): DraftState {
  return {
    access: "editable",
    connection: "online",
    fields: { name: initial.name, description: initial.description },
    saved: { ...initial },
    newer: null,
    confirmCancel: false,
    errors: {},
    message: null,
    notice: null,
  };
}

// Unsaved input is any difference from the last saved draft. Whitespace counts, because save trims it.
export function isDraftDirty(state: DraftState): boolean {
  return state.fields.name !== state.saved.name || state.fields.description !== state.saved.description;
}

// Cancel needs a second click only when it would discard unsaved input.
export function needsCancelConfirmation(state: DraftState): boolean {
  return state.access === "editable" && isDraftDirty(state) && !state.confirmCancel;
}

export function sameFields(a: DraftFields, b: DraftFields): boolean {
  return a.name === b.name && a.description === b.description;
}

// True when the server draft holds different content or a different version than the saved copy.
function differsFromSaved(saved: DraftSnapshot, draft: DraftSnapshot): boolean {
  return draft.version !== saved.version || draft.name !== saved.name || draft.description !== saved.description;
}

export function draftReducer(state: DraftState, event: DraftEvent): DraftState {
  switch (event.type) {
    case "edit": {
      if (state.access === "revoked") return state;
      const errors = { ...state.errors };
      delete errors[event.field];
      return {
        ...state,
        fields: { ...state.fields, [event.field]: event.value },
        errors,
        confirmCancel: false,
        notice: null,
      };
    }
    case "undo": {
      if (state.access === "revoked") return state;
      return {
        ...state,
        fields: { name: state.saved.name, description: state.saved.description },
        errors: {},
        confirmCancel: false,
        message: null,
        notice: isDraftDirty(state) ? "Unsaved changes undone. The last saved draft is shown." : null,
      };
    }
    case "saved": {
      // The server copy becomes the saved copy. The input is replaced only if it is still what was sent.
      const unchangedSinceSend = sameFields(state.fields, event.submitted);
      return {
        ...state,
        connection: "online",
        fields: unchangedSinceSend ? { name: event.draft.name, description: event.draft.description } : state.fields,
        saved: { ...event.draft },
        newer: null,
        errors: {},
        message: null,
        notice: unchangedSinceSend ? "Draft saved." : DRAFT_SAVED_NEWER_INPUT,
      };
    }
    case "refused":
      return { ...state, connection: "online", errors: event.fields, message: event.message, notice: null };
    case "conflict":
      return { ...state, connection: "online", message: DRAFT_CONFLICT, notice: null };
    case "lost":
      // The input stays exactly as typed. Only the connection state and the message change.
      return { ...state, connection: "lost", message: DRAFT_LOST, notice: null };
    case "revoked":
      // Removed permission (PM decision): the typed values stay visible read-only and nothing more is loaded or saved.
      return {
        ...state,
        access: "revoked",
        connection: "online",
        newer: null,
        confirmCancel: false,
        errors: {},
        message: event.message,
        notice: null,
      };
    case "reloaded": {
      // Reconnect. A revoked editor stays revoked until the page is reloaded with the role back.
      if (state.access === "revoked") return { ...state, connection: "online" };
      if (isDraftDirty(state)) {
        if (!differsFromSaved(state.saved, event.draft)) {
          return { ...state, connection: "online", newer: null, message: null, notice: "Reconnected. The draft is up to date." };
        }
        return {
          ...state,
          connection: "online",
          newer: { ...event.draft },
          message: DRAFT_NEWER,
          notice: "Reconnected. Your unsaved input is kept.",
        };
      }
      const changed = differsFromSaved(state.saved, event.draft);
      return {
        ...state,
        connection: "online",
        fields: { name: event.draft.name, description: event.draft.description },
        saved: { ...event.draft },
        newer: null,
        errors: {},
        message: null,
        notice: changed ? "Reconnected. The draft was reloaded." : "Reconnected. The draft is up to date.",
      };
    }
    case "use-newer": {
      if (!state.newer || state.access === "revoked") return state;
      const replacedInput = isDraftDirty(state);
      return {
        ...state,
        fields: { name: state.newer.name, description: state.newer.description },
        saved: { ...state.newer },
        newer: null,
        errors: {},
        confirmCancel: false,
        message: null,
        notice: replacedInput
          ? "Loaded the newer saved draft. Your unsaved input was replaced."
          : "Loaded the newer saved draft.",
      };
    }
    case "cancel-request":
      // First click with unsaved input: ask again, and keep the input.
      if (!needsCancelConfirmation(state)) return state;
      return { ...state, confirmCancel: true, message: DRAFT_CANCEL_CONFIRM, notice: null };
    case "cancelled":
      // Safe cancel: the saved draft is dropped and the values from page load return. The project is unchanged.
      return {
        ...state,
        connection: "online",
        fields: { name: event.project.name, description: event.project.description },
        saved: { name: event.project.name, description: event.project.description, version: 0 },
        newer: null,
        confirmCancel: false,
        errors: {},
        message: null,
        notice: "Draft cancelled. The project was not changed.",
      };
  }
}

// Maps the fixed messages the save and reload actions return to the event the reducer needs.
export function saveFailureEvent(message: string, fields: Record<string, string>): DraftEvent {
  if (message === DRAFT_CONFLICT) return { type: "conflict" };
  if (message === DRAFT_FORBIDDEN) return { type: "revoked", message: DRAFT_REVOKED };
  if (message === DRAFT_UNAVAILABLE) return { type: "lost" };
  return { type: "refused", message, fields };
}
