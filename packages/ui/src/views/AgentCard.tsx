import type { ReactNode } from "react";

import type { Agent } from "../api/types";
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
    <section className="card pad" aria-label={`The agent ${name}`}>
      <h2>{name}</h2>
      <dl>
        <Row name="State">{meaningOf(agent)}</Row>
        <Row name="Model">{agent.model}</Row>
        <Row name="Turn">{agent.turn}</Row>
        <Row name="Tokens">
          {`${agent.input_tokens.toLocaleString()} in, ${agent.output_tokens.toLocaleString()} out`}
        </Row>
        {context !== null && <Row name="Context">{context}</Row>}
        {agent.working_copy !== null && (
          <Row name="Works in">
            {agent.working_copy === "own"
              ? "a working copy of its own"
              : "the working copy of an agent above"}
          </Row>
        )}
        {agent.branch !== null && (
          <Row name="Branch">
            <code className="branch">{agent.branch}</code>
          </Row>
        )}
      </dl>
    </section>
  );
}

function Row({ name, children }: { name: string; children: ReactNode }) {
  return (
    <>
      <dt>{name}</dt>
      <dd>{children}</dd>
    </>
  );
}

function meaningOf(agent: Agent): string {
  if (agent.commands.length > 0) return "waits for a verdict on a command";
  if (agent.state === "waiting" && agent.question !== null) {
    return "waits for an answer";
  }
  return MEANING[agent.state];
}
