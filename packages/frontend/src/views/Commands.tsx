import { useId, useState } from "react";

import { post } from "../api/post";
import type { Agent } from "../api/types";
import { Ask } from "../blocks/Ask";
import { Button, Buttons } from "../blocks/Button";
import { OnlyOwnerDecides, useMay } from "./access";
import { showHidden } from "./hidden";
import { AskedSince } from "./Question";
import type { Asked } from "./Question";
import { useSending } from "./sending";

type Command = Agent["commands"][number];

/** The commands of an agent that run only when a person allows them. */
export function Commands({ agent, name, way, sinceOf }: OfAgentProps) {
  return agent.commands.map((command) => {
    const at = sinceOf?.(command);
    return (
      <WaitingCommand
        key={keyOf(command)}
        agentId={agent.id}
        name={name}
        command={command}
        way={way}
        since={at === undefined ? undefined : <AskedSince agent={name} at={at} />}
      />
    );
  });
}

interface OfAgentProps extends Pick<Asked, "way"> {
  agent: Agent;
  name: string;
  /** Since when a command waits, where the page knows it. A run does not tell it. */
  sinceOf?: ((command: Command) => string | undefined) | undefined;
}

/** An id can come again in a later answer of the model. */
export function keyOf(command: Command): string {
  return `${String(command.step)} ${command.call_id}`;
}

interface Props extends Asked {
  agentId: string;
  name: string;
  command: Command;
}

/** A command with more lines than these says how many it has. */
const SEEN_AT_ONCE = 20;

/** One command, with the choice to allow or refuse it. */
export function WaitingCommand({ agentId, name, command, way, since, note }: Props) {
  // The command goes away when the server says that the agent changed.
  const [sent, setSent] = useState(false);
  const { sending, failed, send } = useSending();
  const mayDecide = useMay("own");
  const id = useId();
  const lines = command.command.trimEnd().split("\n").length;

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
    <Ask label={`A command of ${name}`} way={way} since={since}>
      <h3>May the agent {name} run this command?</h3>
      {lines > SEEN_AT_ONCE && <p className="hint">The command has {lines} lines.</p>}
      <pre id={id}>{showHidden(command.command)}</pre>
      <p className="reason">
        The judge is unsure. <span className="asked">{showHidden(command.reason)}</span>
      </p>
      {note !== undefined && <p className="hint">{note}</p>}
      {mayDecide ? (
        <Buttons>
          <Button
            look="main"
            aria-describedby={id}
            disabled={sending || sent}
            onClick={() => {
              decide("allow");
            }}
          >
            Allow
          </Button>
          <Button
            aria-describedby={id}
            disabled={sending || sent}
            onClick={() => {
              decide("refuse");
            }}
          >
            Refuse
          </Button>
        </Buttons>
      ) : (
        <OnlyOwnerDecides />
      )}
      {failed !== null && <p role="alert">The verdict could not be sent. {failed}</p>}
    </Ask>
  );
}
