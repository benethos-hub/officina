import { useState } from "react";

import { post } from "../api/post";
import type { Agent } from "../api/types";
import { showHidden } from "./hidden";
import { useSending } from "./sending";

type Command = Agent["commands"][number];

/** The commands of an agent that run only when a person allows them. */
export function Commands({ agent, name }: { agent: Agent; name: string }) {
  return agent.commands.map((command) => (
    <WaitingCommand
      key={keyOf(command)}
      agentId={agent.id}
      name={name}
      command={command}
    />
  ));
}

/** An id can come again in a later answer of the model. */
export function keyOf(command: Command): string {
  return `${String(command.step)} ${command.call_id}`;
}

interface Props {
  agentId: string;
  name: string;
  command: Command;
}

/** One command, with the choice to allow or refuse it. */
export function WaitingCommand({ agentId, name, command }: Props) {
  // The command goes away when the server says that the agent changed.
  const [sent, setSent] = useState(false);
  const { sending, failed, send } = useSending();

  function decide(verdict: "allow" | "refuse") {
    void send(async () => {
      await post(`/api/agents/${encodeURIComponent(agentId)}/verdict`, {
        step: command.step,
        call_id: command.call_id,
        verdict,
      });
      setSent(true);
    });
  }

  return (
    <section className="form question" aria-label={`A command of ${name}`}>
      <h3>May the agent {name} run this command?</h3>
      <pre>{showHidden(command.command)}</pre>
      <p>The judge is unsure:</p>
      <pre>{showHidden(command.reason)}</pre>
      <span className="marks">
        {(["allow", "refuse"] as const).map((verdict) => (
          <button
            key={verdict}
            type="button"
            disabled={sending || sent}
            onClick={() => {
              decide(verdict);
            }}
          >
            {verdict === "allow" ? "Allow" : "Refuse"}
          </button>
        ))}
      </span>
      {failed !== null && <p role="alert">The verdict could not be sent. {failed}</p>}
    </section>
  );
}
