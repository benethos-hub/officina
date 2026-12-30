import type { Agent } from "../api/types";
import { useTimeline } from "../live/events";
import { useAnswer } from "../live/signs";
import { nameAgents } from "./AgentTree";
import { sayAnswer, sayContext } from "./answers";
import { atWork } from "./atWork";
import { MessageToRun } from "./MessageToRun";

interface Props {
  runId: string;
  /** A person can write to its agents. */
  takesMessages?: boolean;
}

/** How far the agents of a run are that work now, and the field to write to them. */
export function Progress({ runId, takesMessages = true }: Props) {
  const { agents } = useTimeline(runId);
  const names = nameAgents(agents);
  return (
    <>
      {atWork(agents).map((agent) => (
        <OfAgent key={agent.id} agent={agent} name={names.get(agent.id) ?? ""} />
      ))}
      {takesMessages && <MessageToRun agents={agents} />}
    </>
  );
}

function OfAgent({ agent, name }: { agent: Agent; name: string }) {
  const answer = useAnswer(agent.id);
  const context = sayContext(agent);
  if (answer === null && context === null) return null;
  return (
    // It changes each second. The history around it would read that aloud.
    <p className="meta" role="note" aria-label={`Progress of ${name}`} aria-live="off">
      <span>{name}</span>
      {answer !== null && <span>{sayAnswer(answer)}</span>}
      {context !== null && <span>Context: {context}</span>}
    </p>
  );
}
