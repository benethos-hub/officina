import { useEffect, useState } from "react";

import type { Agent, RunOfThread } from "../api/types";
import { AGENTS_ALONE, useTimeline } from "../live/events";
import { useAnswer } from "../live/signs";
import { nameAgents } from "./AgentTree";
import { sayAnswer } from "./answers";
import { atWork } from "./atWork";
import { ContextUsed } from "./ContextUsed";
import type { ReportAgents } from "./followedRuns";
import { MessageToRun } from "./MessageToRun";
import { Paused } from "./Paused";
import { isAtWork } from "./result";

interface Props {
  run: RunOfThread;
  /** The project of the run, or null in a chat. */
  projectId: string | null;
  /** A person can write to its agents. */
  takesMessages?: boolean;
  /** Put a text into the field for the next task. Left out where there is no field. */
  offer?: ((text: string) => void) | undefined;
  /** Where the page wants to know the agents of the run. */
  report?: ReportAgents | undefined;
}

/**
 * How far the agents of a run are that work now, and the field to write to them. Both go
 * away when the run ends. A field in which something stands stays until it is empty.
 */
export function Progress(props: Props) {
  const { run, projectId, takesMessages = true, offer, report } = props;
  const [holds, setHolds] = useState(false);
  if (run.state !== "running" && !holds) return null;
  return (
    <OfRun
      runId={run.id}
      projectId={projectId}
      takesMessages={takesMessages}
      hold={setHolds}
      offer={isAtWork([run]) ? undefined : offer}
      report={report}
    />
  );
}

interface OfRunProps {
  runId: string;
  projectId: string | null;
  takesMessages: boolean;
  /** Called when something stands in the field, and when it is empty again. */
  hold: (holds: boolean) => void;
  /** Put a text into the field for the next task. Left out while the run goes on. */
  offer: ((text: string) => void) | undefined;
  report: ReportAgents | undefined;
}

function OfRun({ runId, projectId, takesMessages, hold, offer, report }: OfRunProps) {
  const { agents } = useTimeline(runId, AGENTS_ALONE);
  useEffect(() => {
    report?.(runId, agents);
  }, [report, runId, agents]);
  // The page follows the run no longer, so nothing of it waits there.
  useEffect(
    () => () => {
      report?.(runId, []);
    },
    [report, runId],
  );
  const names = nameAgents(agents);
  return (
    <>
      {atWork(agents).map((agent) => (
        <OfAgent key={agent.id} agent={agent} name={names.get(agent.id) ?? ""} />
      ))}
      {takesMessages && (
        <MessageToRun agents={agents} projectId={projectId} hold={hold} offer={offer} />
      )}
    </>
  );
}

function OfAgent({ agent, name }: { agent: Agent; name: string }) {
  const answer = useAnswer(agent.id);
  const known = agent.context_tokens != null;
  if (answer === null && !known && agent.state !== "paused") return null;
  return (
    <>
      {/* It changes each second. The history around it would read that aloud. */}
      <p className="meta" role="note" aria-label={`Progress of ${name}`} aria-live="off">
        <span>{name}</span>
        {answer !== null && <span>{sayAnswer(answer)}</span>}
        {known && (
          <span>
            Context: <ContextUsed agent={agent} inLine />
          </span>
        )}
      </p>
      <Paused agent={agent} name={name} />
    </>
  );
}
