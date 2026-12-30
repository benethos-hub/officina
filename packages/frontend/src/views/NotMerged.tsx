import type { Agent, Event } from "../api/types";
import { AgentChip } from "./AgentTree";
import { Branch } from "./Branch";
import { Commit } from "./Commit";

type BranchLeft = Extract<Event, { kind: "branch_left" }>;

interface Props {
  events: Event[];
  agents: Agent[];
  /** The names of the agents by their ids. */
  names: Map<string, string>;
  pick: (id: string) => void;
}

/**
 * The work of agents that no agent above them took into its own, and where it lies.
 *
 * An agent can leave work out on purpose, such as that of an agent that failed. So
 * this is no alarm.
 */
export function NotMerged({ events, agents, names, pick }: Props) {
  const left = inTheRepository(events);
  if (left.length === 0) return null;
  return (
    <section aria-label="Work that is not merged">
      <h2>Not merged</h2>
      <p className="hint">
        The agent above did not take this work into its own. It can have had a reason. Each
        branch stays in the repository.
      </p>
      <ul className="notmerged">
        {left.map(({ data }) => {
          const agent = agents.find((one) => one.branch === data.branch);
          return (
            <li key={data.branch}>
              {agent !== undefined && (
                <button
                  type="button"
                  className="agent"
                  onClick={() => {
                    pick(agent.id);
                  }}
                >
                  <AgentChip agent={agent} /> <span>{names.get(agent.id)}</span>
                </button>
              )}
              <Branch name={data.branch} />
              <p className="hint">
                Commit <Commit name={data.commit} />
              </p>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

/**
 * The branches that nobody can merge any more in this run, each once.
 *
 * On its way up a branch can lie in the copy of an agent that still works. After a lost
 * worker an agent can name one twice.
 */
function inTheRepository(events: Event[]): BranchLeft[] {
  const left = new Map<string, BranchLeft>();
  for (const event of events) {
    if (event.kind !== "branch_left" || event.data.origin !== null) continue;
    left.set(event.data.branch, event);
  }
  return [...left.values()];
}
