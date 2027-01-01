import type { Agent } from "../api/types";
import { Chip } from "../blocks/Chip";
import type { Look } from "../blocks/Chip";
import { isForPerson } from "./whyPaused";

const STATE: Record<Agent["state"], [Look, string]> = {
  ready: ["idle", "ready"],
  working: ["run", "works"],
  waiting: ["idle", "waits"],
  paused: ["pause", "paused"],
  finished: ["ok", "finished"],
  failed: ["bad", "failed"],
  stopped: ["idle", "stopped"],
};

/** Name each agent by its place in the run and its type. */
export function nameAgents(agents: Agent[]): Map<string, string> {
  return new Map(
    agents.map((agent, index) => [agent.id, `${String(index + 1)} ${agent.type}`]),
  );
}

interface Props {
  agents: Agent[];
  /** The agent that is shown at the side. */
  picked: string | undefined;
  pick: (id: string) => void;
}

/** Shows the agents of a run below those that spawned them. */
export function AgentTree({ agents, picked, pick }: Props) {
  const names = nameAgents(agents);

  function branch(parentId: string | null) {
    const children = agents.filter((agent) => agent.parent_id === parentId);
    if (children.length === 0) return null;
    return (
      <ul className="agents">
        {children.map((agent) => (
          <li key={agent.id}>
            <button
              type="button"
              className="agent"
              aria-pressed={agent.id === picked}
              onClick={() => {
                pick(agent.id);
              }}
            >
              <AgentChip agent={agent} /> <span>{names.get(agent.id)}</span>
            </button>
            {branch(agent.id)}
          </li>
        ))}
      </ul>
    );
  }

  return branch(null);
}

/** How an agent stands. What needs a person comes first. */
export function AgentChip({ agent }: { agent: Agent }) {
  const asksAPerson = agent.parent_id === null && agent.question !== null;
  if (agent.commands.length > 0 || (agent.state === "waiting" && asksAPerson)) {
    return <Chip look="wait">asks</Chip>;
  }
  if (agent.state === "paused" && isForPerson(agent.pause_reason)) {
    return <Chip look="wait">paused</Chip>;
  }
  const [look, words] = STATE[agent.state];
  return <Chip look={look}>{words}</Chip>;
}
