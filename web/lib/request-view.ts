// The request states shown by the portal, in the order of the main path. Kept here so every page shows the same
// names and colours. A test compares the list with RequestState in api/app/domain/request_state.py.
export const REQUEST_STATES = [
  "Pending",
  "Claimed",
  "CodeReady",
  "NeedsCorrection",
  "Validated",
  "CodeCommitted",
  "Planning",
  "AwaitingApproval",
  "Applying",
  "Verifying",
  "Completed",
  "Failed",
  "Rejected",
] as const;

export type KnownRequestState = (typeof REQUEST_STATES)[number];

type Tone = "neutral" | "working" | "attention" | "good" | "bad";

const STATES: Record<KnownRequestState, { label: string; tone: Tone; note: string | null }> = {
  Pending: { label: "Pending", tone: "neutral", note: null },
  Claimed: { label: "Claimed", tone: "working", note: null },
  CodeReady: { label: "Code ready", tone: "working", note: null },
  NeedsCorrection: {
    label: "Needs correction",
    tone: "attention",
    note: "The submitted code needs a correction. An agent can claim it again, or the request can be rejected.",
  },
  Validated: { label: "Validated", tone: "good", note: null },
  CodeCommitted: { label: "Code committed", tone: "working", note: "The checked code is committed. The plan comes next." },
  Planning: { label: "Planning", tone: "working", note: "A plan is being prepared." },
  AwaitingApproval: {
    label: "Awaiting approval",
    tone: "attention",
    note: "The plan waits for an independent approval. Approval is not available on this page.",
  },
  Applying: { label: "Applying", tone: "working", note: "The approved plan is being applied." },
  Verifying: { label: "Verifying", tone: "working", note: "The result is being verified. The request is not complete yet." },
  Completed: { label: "Completed", tone: "good", note: null },
  Failed: { label: "Failed", tone: "bad", note: null },
  Rejected: { label: "Rejected", tone: "bad", note: null },
};

// The main path of a request. NeedsCorrection, Failed and Rejected are shown only when they are the current state.
export const PROGRESS_PATH: readonly KnownRequestState[] = REQUEST_STATES.filter(
  (s) => s !== "NeedsCorrection" && s !== "Failed" && s !== "Rejected",
);

// Takes any string: the API may add states. An unknown state is shown as it is, in the neutral style.
function known(state: string) {
  return Object.hasOwn(STATES, state) ? STATES[state as KnownRequestState] : null;
}

// The operation the API sends, shown in the words the portal uses. An unknown operation is shown as it is.
const OPERATION_LABELS: Readonly<Record<string, string>> = { create: "Create", modify: "Modify" };

export function operationLabel(operation: string): string {
  return Object.hasOwn(OPERATION_LABELS, operation) ? OPERATION_LABELS[operation] : operation;
}

export function stateLabel(state: string): string {
  return known(state)?.label ?? state;
}

export function stateTone(state: string): Tone {
  return known(state)?.tone ?? "neutral";
}

export function stateNote(state: string): string | null {
  return known(state)?.note ?? null;
}
