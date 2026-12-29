// Helpers for the change request list page (app/requests/page.tsx). They live here, not in the page file, because
// a Next.js page may export only its page component and the route config names (Next 16 build rule).

export const PAGE_SIZE = 25;

export const REQUEST_STATE_OPTIONS = [
  "Pending",
  "Claimed",
  "CodeReady",
  "NeedsCorrection",
  "Validated",
  "Completed",
  "Failed",
  "Rejected",
] as const;

export function pageNumber(raw: string | undefined): number {
  const n = Number(raw);
  return Number.isInteger(n) && n >= 1 && n <= 10000 ? n : 1;
}

export function stateFilter(raw: string | undefined): string | undefined {
  return raw && (REQUEST_STATE_OPTIONS as readonly string[]).includes(raw) ? raw : undefined;
}
