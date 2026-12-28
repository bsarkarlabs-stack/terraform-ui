import { RequestState } from "@/lib/mock-data";
import { stateTone } from "@/lib/request-view";

export function StateBadge({ state }: { state: RequestState }) {
  return <span className={`badge ${stateTone(state)}`}>{state}</span>;
}
