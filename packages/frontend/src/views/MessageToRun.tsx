import { useState } from "react";

import type { Agent } from "../api/types";
import { useMay } from "./access";
import { nameAgents } from "./AgentTree";
import { atWork } from "./atWork";
import { MessageField } from "./MessageField";

/** The field to write to the agent of a run that is at work. */
interface Props {
  agents: Agent[];
  /** The project of the run, or null in a chat. */
  projectId: string | null;
  /** Called when something stands in the field, and when it is empty again. */
  hold: (holds: boolean) => void;
  /** Put a text into the field for the next task. Left out while the run goes on. */
  offer: ((text: string) => void) | undefined;
}

export function MessageToRun({ agents, projectId, hold, offer }: Props) {
  const [picked, setPicked] = useState<string | null>(null);
  // The agent for which something stands in the field.
  const [held, setHeld] = useState<string | null>(null);
  const mayWrite = useMay("operate");
  const names = nameAgents(agents);
  const working = atWork(agents);
  // What stands in the field stays with its agent. Without that, the one that was picked
  // can have ended since.
  const agent =
    agents.find((one) => one.id === held) ??
    working.find((one) => one.id === picked) ??
    working[0];
  if (!mayWrite || agent === undefined) return null;
  const offered = working.includes(agent) ? working : [agent, ...working];
  return (
    <>
      {offered.length > 1 && (
        <select
          className="field small"
          aria-label="Agent"
          value={agent.id}
          onChange={(changed) => {
            setPicked(changed.target.value);
            // What stands in the field goes along.
            if (held !== null) setHeld(changed.target.value);
          }}
        >
          {offered.map((one) => (
            <option key={one.id} value={one.id}>
              {names.get(one.id)}
            </option>
          ))}
        </select>
      )}
      <MessageField
        agent={agent}
        name={names.get(agent.id) ?? ""}
        projectId={projectId}
        others={working.length > 0}
        hold={(holds) => {
          setHeld(holds ? agent.id : null);
          hold(holds);
        }}
        offer={offer}
      />
    </>
  );
}
