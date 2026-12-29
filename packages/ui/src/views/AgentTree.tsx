import type { Agent } from "../api/types";

const MEANING: Record<Agent["state"], string> = {
  ready: "waits for a worker",
  working: "is working",
  waiting: "waits for a result",
  finished: "has finished",
  failed: "has failed",
  stopped: "was stopped",
};

/** Name each agent by its place in the run and its type. */
export function nameAgents(agents: Agent[]): Map<string, string> {
  return new Map(
    agents.map((agent, index) => [agent.id, `${String(index + 1)} ${agent.type}`]),
  );
}

interface Props {
  agents: Agent[];
  /** The agent whose events are shown, or null for all of them. */
  chosen: string | null;
  choose: (id: string | null) => void;
}

/** Shows the agents of a run below those that spawned them. */
export function AgentTree({ agents, chosen, choose }: Props) {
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
              aria-pressed={agent.id === chosen}
              onClick={() => {
                choose(agent.id === chosen ? null : agent.id);
              }}
            >
              {names.get(agent.id)}
            </button>{" "}
            <State agent={agent} />{" "}
            <Copy agent={agent} />
            <span className="tokens">
              Tokens: {agent.input_tokens} in, {agent.output_tokens} out
            </span>
            {branch(agent.id)}
          </li>
        ))}
      </ul>
    );
  }

  return branch(null);
}

function State({ agent }: { agent: Agent }) {
  let meaning = MEANING[agent.state];
  if (agent.commands.length > 0) meaning = "waits for a verdict on a command";
  else if (agent.state === "waiting" && agent.question !== null)
    meaning = "waits for an answer";
  return <span className={`state ${agent.state}`}>{meaning}</span>;
}

/** Where an agent changes files, and the branch once its work is stored. */
function Copy({ agent }: { agent: Agent }) {
  if (agent.working_copy === null) return null;
  return (
    <>
      <span className="copy">
      {agent.working_copy === "own"
        ? "in a working copy of its own"
        : "in the working copy of an agent above"}
      {agent.branch !== null && `, stored in the branch ${agent.branch}`}
      </span>{" "}
    </>
  );
}
