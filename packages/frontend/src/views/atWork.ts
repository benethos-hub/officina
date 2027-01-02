import type { Agent } from "../api/types";
import { isForPerson } from "./whyPaused";

const ENDS = new Set<Agent["state"]>(["finished", "failed", "stopped"]);

export function hasEnded(agent: Agent): boolean {
  return ENDS.has(agent.state);
}

/** Whether something of an agent waits for a person: a command, or its question. */
export function asksAPerson(agent: Agent): boolean {
  return agent.commands.length > 0 || (agent.parent_id === null && agent.question !== null);
}

/** Whether an agent is paused until a person acts. */
export function isPausedForPerson(agent: Agent): boolean {
  return agent.state === "paused" && isForPerson(agent.pause_reason);
}

/** Why an agent gets no message any more. */
export function sayEnded(name: string): string {
  return `The agent ${name} is at its end. It takes no message.`;
}

/**
 * Find the agents that a message to the run is meant for.
 *
 * That is the first agent. When it waits for others, it is those of them that
 * are not at their end, and so on down the tree.
 */
export function atWork(agents: Agent[]): Agent[] {
  function below(agent: Agent): Agent[] {
    const waits = agent.state === "waiting" && agent.question === null;
    if (!waits || agent.commands.length > 0) return [agent];
    const children = agents.filter(
      (one) => one.parent_id === agent.id && !hasEnded(one),
    );
    // Without a child at work its results are on their way to it.
    return children.length === 0 ? [agent] : children.flatMap(below);
  }

  const root = agents.find((agent) => agent.parent_id === null);
  return root === undefined || hasEnded(root) ? [] : below(root);
}
