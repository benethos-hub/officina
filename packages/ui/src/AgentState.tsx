import type { Agent } from "./api/types";

const MEANING: Record<Agent["state"], string> = {
  ready: "waits for a worker",
  working: "is working",
  waiting: "waits for a result",
  finished: "has finished",
  failed: "has failed",
  stopped: "was stopped",
};

/** Says in one line what an agent is doing and what it has used. */
export function AgentState({ agent }: { agent: Agent }) {
  return (
    <li>
      The agent {agent.type} <span className={`state ${agent.state}`}>{MEANING[agent.state]}</span>.{" "}
      <span className="tokens">
        Tokens: {agent.input_tokens} in, {agent.output_tokens} out
      </span>
    </li>
  );
}
