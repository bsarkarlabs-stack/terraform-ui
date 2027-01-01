// Withdraw a change request (D-043). Pure rules only: which states allow a withdrawal and how the reason is checked.
// The API is the authority: it refuses a withdrawal by a user who is neither the creator nor a project admin, and it
// refuses a state outside its own set. These rules only decide what the page offers.

// The states the API accepts for a withdrawal (api/app/domain/request_state.py, WITHDRAWABLE).
export const WITHDRAWABLE_STATES: readonly string[] = ["Pending", "Claimed", "NeedsCorrection", "CodeReady"];

export const WITHDRAW_REASON_MAX = 500;

export function canWithdraw(state: string): boolean {
  return WITHDRAWABLE_STATES.includes(state);
}

// The reason is optional. It is limited to the same length the API accepts.
export function withdrawReasonError(reason: string): string | null {
  if (reason.length > WITHDRAW_REASON_MAX) {
    return `The reason is longer than ${WITHDRAW_REASON_MAX} characters. Shorten it and try again.`;
  }
  return null;
}
