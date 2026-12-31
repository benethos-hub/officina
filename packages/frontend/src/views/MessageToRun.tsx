import { useState } from "react";

import type { Agent } from "../api/types";
import { nameAgents } from "./AgentTree";
import { atWork } from "./atWork";
import { MessageField } from "./MessageField";

/** The field to write to the agent of a run that is at work. */
interface Props {
  agents: Agent[];
  /** The project of the run, or null in a chat. */
  projectId: string | null;
}

export function MessageToRun({ agents, projectId }: Props) {
  const [picked, setPicked] = useState<string | null>(null);
  const names = nameAgents(agents);
  const working = atWork(agents);
  // The one that was picked can have ended since.
  const agent = working.find((one) => one.id === picked) ?? working[0];
  if (agent === undefined) return null;
  return (
    <>
      {working.length > 1 && (
        <select
          className="field small"
          aria-label="Agent"
          value={agent.id}
          onChange={(changed) => {
            setPicked(changed.target.value);
          }}
        >
          {working.map((one) => (
            <option key={one.id} value={one.id}>
              {names.get(one.id)}
            </option>
          ))}
        </select>
      )}
      {/* What is written stays when another agent takes over. */}
      <MessageField agent={agent} name={names.get(agent.id) ?? ""} projectId={projectId} />
    </>
  );
}
