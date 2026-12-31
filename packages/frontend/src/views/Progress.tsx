import { useState } from "react";

import type { Agent, RunOfThread } from "../api/types";
import { useTimeline } from "../live/events";
import { useAnswer } from "../live/signs";
import { nameAgents } from "./AgentTree";
import { sayAnswer } from "./answers";
import { atWork } from "./atWork";
import { ContextUsed } from "./ContextUsed";
import { MessageToRun } from "./MessageToRun";

interface Props {
  run: RunOfThread;
  /** The project of the run, or null in a chat. */
  projectId: string | null;
  /** A person can write to its agents. */
  takesMessages?: boolean;
}

/**
 * How far the agents of a run are that work now, and the field to write to them. Both go
 * away when the run ends. A field in which something stands stays until it is empty.
 */
export function Progress({ run, projectId, takesMessages = true }: Props) {
  const [holds, setHolds] = useState(false);
  if (run.state !== "running" && !holds) return null;
  return (
    <OfRun runId={run.id} projectId={projectId} takesMessages={takesMessages} hold={setHolds} />
  );
}

interface OfRunProps {
  runId: string;
  projectId: string | null;
  takesMessages: boolean;
  /** Called when something stands in the field, and when it is empty again. */
  hold: (holds: boolean) => void;
}

function OfRun({ runId, projectId, takesMessages, hold }: OfRunProps) {
  const { agents } = useTimeline(runId);
  const names = nameAgents(agents);
  return (
    <>
      {atWork(agents).map((agent) => (
        <OfAgent key={agent.id} agent={agent} name={names.get(agent.id) ?? ""} />
      ))}
      {takesMessages && <MessageToRun agents={agents} projectId={projectId} hold={hold} />}
    </>
  );
}

function OfAgent({ agent, name }: { agent: Agent; name: string }) {
  const answer = useAnswer(agent.id);
  const known = agent.context_tokens != null;
  if (answer === null && !known) return null;
  return (
    // It changes each second. The history around it would read that aloud.
    <p className="meta" role="note" aria-label={`Progress of ${name}`} aria-live="off">
      <span>{name}</span>
      {answer !== null && <span>{sayAnswer(answer)}</span>}
      {known && (
        <span>
          Context: <ContextUsed agent={agent} inLine />
        </span>
      )}
    </p>
  );
}
