// K03 simulated connection outcome, as one line of text. Pure: no server import, so it runs in the client and in tests.
// A failed request shows its own message. It is never turned into "unavailable", which would hide the reason.

export type ConnectionTestData = { status: string; reason: string | null; checked_at: string | null };

export type ConnectionOutcome = { ok: true; data: ConnectionTestData } | { ok: false; message: string };

const LABELS: Record<string, string> = {
  available: "Available",
  unavailable: "Unavailable",
  not_tested: "Not tested",
};

export function describeConnectionOutcome(outcome: ConnectionOutcome): string {
  if (!outcome.ok) return outcome.message;
  const { status, reason, checked_at } = outcome.data;
  const parts = [LABELS[status] ?? "Unknown status"];
  if (reason) parts.push(reason);
  if (checked_at) parts.push(`checked ${checked_at}`);
  return parts.join(". ");
}
