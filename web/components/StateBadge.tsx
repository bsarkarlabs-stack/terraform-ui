import { stateLabel, stateTone } from "@/lib/request-view";

export function StateBadge({ state }: { state: string }) {
  return <span className={`badge ${stateTone(state)}`}>{stateLabel(state)}</span>;
}
