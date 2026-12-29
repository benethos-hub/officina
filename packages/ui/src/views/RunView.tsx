import { useState } from "react";

import type { Event, Run } from "../api/types";
import { pairChecks, pairResults, useTimeline } from "../live/events";
import { useRun } from "../live/runs";
import { PROJECTS, RUNS, projectAddress, threadAddress } from "./address";
import { AgentTree, nameAgents } from "./AgentTree";
import { Commands } from "./Commands";
import { Connection } from "./Connection";
import { EventView } from "./EventView";
import { Path } from "./Path";
import { Question } from "./Question";
import { StopRun } from "./StopRun";

const ENDS = new Set(["finished", "failed", "stopped"]);

/** Shows the agents of a run and a timeline that grows while they work. */
export function RunView({ runId }: { runId: string }) {
  const { events, agents, connected, unknown } = useTimeline(runId);
  const run = useRun(runId);
  const [chosen, setChosen] = useState<string | null>(null);
  const results = pairResults(events);
  const checks = pairChecks(events);
  // A result and the check of a command are shown with their call.
  const paired = new Set(
    [...results.values(), ...checks.values()].map((event) => event.position),
  );
  const newest = new Map(events.map((event) => [event.agent_id, event.position]));
  const names = nameAgents(agents);
  const root = agents.find((agent) => agent.parent_id === null);
  const ended = new Set(
    agents.filter((agent) => ENDS.has(agent.state)).map((agent) => agent.id),
  );

  function isShown(event: Event) {
    return (
      !paired.has(event.position) && (chosen === null || event.agent_id === chosen)
    );
  }

  return (
    <section>
      <Path steps={run === null ? [{ label: "Run" }] : stepsTo(run)} />
      <h1>Run {runId}</h1>
      {unknown ? (
        <p role="alert">The server knows no run with this id.</p>
      ) : (
        <Connection connected={connected} known={events.length > 0} />
      )}
      {root !== undefined && !ended.has(root.id) && <StopRun runId={runId} />}
      <AgentTree agents={agents} chosen={chosen} choose={setChosen} />
      {root !== undefined && root.question !== null && (
        // The key empties the field for the next question.
        <Question key={root.question} agent={root} />
      )}
      {agents.map((agent) => (
        <Commands key={agent.id} agent={agent} name={names.get(agent.id) ?? ""} />
      ))}
      {chosen !== null && (
        <p>
          The events of the agent {names.get(chosen)}.{" "}
          <button
            type="button"
            onClick={() => {
              setChosen(null);
            }}
          >
            Show all events
          </button>
        </p>
      )}
      <ol className="timeline">
        {events.filter(isShown).map((event) => (
          <EventView
            key={event.position}
            event={event}
            agent={agents.length > 1 ? names.get(event.agent_id) : undefined}
            result={results.get(event.position)}
            check={checks.get(event.position)}
            last={
              event.position === newest.get(event.agent_id) && !ended.has(event.agent_id)
            }
          />
        ))}
      </ol>
    </section>
  );
}

/** The way to a run, through its project and its thread when it has them. */
function stepsTo(run: Run) {
  if (run.project_id === null || run.thread_id === null) {
    return [{ label: "Runs without a project", address: RUNS }, { label: "Run" }];
  }
  return [
    { label: "Projects", address: PROJECTS },
    { label: run.project ?? "", address: projectAddress(run.project_id) },
    { label: run.thread ?? "", address: threadAddress(run.thread_id) },
    { label: `Run ${String(run.place)}` },
  ];
}
