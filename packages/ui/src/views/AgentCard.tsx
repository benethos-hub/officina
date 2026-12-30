import type { Agent } from "../api/types";
import { Fact, Facts } from "../blocks/Card";
import { sayContext } from "./answers";

const MEANING: Record<Agent["state"], string> = {
  ready: "waits for a worker",
  working: "is working",
  waiting: "waits for a result",
  finished: "has finished",
  failed: "has failed",
  stopped: "was stopped",
};

/** What there is to know about one agent of a run. */
export function AgentCard({ agent, name }: { agent: Agent; name: string }) {
  const context = sayContext(agent);
  return (
    <section aria-label={`The agent ${name}`}>
      <h2>{name}</h2>
      <Facts>
        <Fact name="State">{meaningOf(agent)}</Fact>
        <Fact name="Model">{agent.model}</Fact>
        <Fact name="Turn">{agent.turn}</Fact>
        <Fact name="Tokens">
          {`${agent.input_tokens.toLocaleString()} in, ${agent.output_tokens.toLocaleString()} out`}
        </Fact>
        {context !== null && <Fact name="Context">{context}</Fact>}
        {agent.working_copy !== null && (
          <Fact name="Works in">
            {agent.working_copy === "own"
              ? "a working copy of its own"
              : "the working copy of an agent above"}
          </Fact>
        )}
        {agent.branch !== null && (
          <Fact name="Branch" wide>
            <code className="branch">{agent.branch}</code>
          </Fact>
        )}
      </Facts>
    </section>
  );
}

function meaningOf(agent: Agent): string {
  if (agent.commands.length > 0) return "waits for a verdict on a command";
  if (agent.state === "waiting" && agent.question !== null) {
    return "waits for an answer";
  }
  return MEANING[agent.state];
}
