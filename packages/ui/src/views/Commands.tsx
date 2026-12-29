import { useState } from "react";

import { post } from "../api/post";
import type { Agent } from "../api/types";

type Command = Agent["commands"][number];

/** The commands of an agent that run only when a person allows them. */
export function Commands({ agent, name }: { agent: Agent; name: string }) {
  return agent.commands.map((command) => (
    <WaitingCommand
      // An id can come again in a later answer of the model.
      key={`${String(command.step)} ${command.call_id}`}
      agentId={agent.id}
      name={name}
      command={command}
    />
  ));
}

interface Props {
  agentId: string;
  name: string;
  command: Command;
}

function WaitingCommand({ agentId, name, command }: Props) {
  const [sending, setSending] = useState(false);
  const [failed, setFailed] = useState(false);

  async function decide(verdict: "allow" | "refuse") {
    setSending(true);
    setFailed(false);
    try {
      // The command goes away when the server says that the agent changed.
      await post(`/api/agents/${encodeURIComponent(agentId)}/verdict`, {
        step: command.step,
        call_id: command.call_id,
        verdict,
      });
    } catch {
      setFailed(true);
      setSending(false);
    }
  }

  return (
    <section className="form question" aria-label={`A command of ${name}`}>
      <h3>May the agent {name} run this command?</h3>
      <pre>{showHidden(command.command)}</pre>
      <p>The judge is unsure:</p>
      <pre>{command.reason}</pre>
      <p>
        <button type="button" disabled={sending} onClick={() => void decide("allow")}>
          Allow
        </button>{" "}
        <button type="button" disabled={sending} onClick={() => void decide("refuse")}>
          Refuse
        </button>
      </p>
      {failed && <p role="alert">The verdict could not be sent.</p>}
    </section>
  );
}

/**
 * Write out each character that nobody sees or that changes the order of
 * others. A command could look harmless with them.
 */
export function showHidden(text: string): string {
  return text.replace(/[^\P{C}\n\t]|[^\P{Z} ]/gu, (character) => {
    const code = character.codePointAt(0) ?? 0;
    return `\\u{${code.toString(16)}}`;
  });
}
