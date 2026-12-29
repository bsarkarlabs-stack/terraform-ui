import type { AgentOut } from "../../lib/api/types";
import { isSimulatedAgent, SIMULATED_AGENT_BADGE } from "../../lib/agent-sessions";

// The agent name in a session row, with the simulated-agent badge beside it when the API says the session came from
// the test client (A9, C9-4). A real Cursor session (cursor_manual) or a dashboard source never gets the badge.
// The table is the same at every width: on small screens it scrolls sideways, so the badge is in both layouts.
export function AgentName({ agent }: { agent: Pick<AgentOut, "name" | "source"> }) {
  return (
    <>
      {agent.name}
      {isSimulatedAgent(agent) && (
        <>
          {" "}
          <span className="badge neutral">{SIMULATED_AGENT_BADGE}</span>
        </>
      )}
    </>
  );
}
