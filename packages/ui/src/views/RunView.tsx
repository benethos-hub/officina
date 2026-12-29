import { useState } from "react";

import type { Agent, Event, Run } from "../api/types";
import { pairChecks, pairResults, useTimeline } from "../live/events";
import type { Timeline } from "../live/events";
import { useRun } from "../live/runs";
import { OVERVIEW, RUNS, projectAddress, threadAddress } from "./address";
import { useProjectOfPage } from "./chosen";
import { AgentCard } from "./AgentCard";
import { AgentTree, nameAgents } from "./AgentTree";
import { atWork, hasEnded } from "./atWork";
import { RunChip } from "./RunChip";
import { Commands } from "./Commands";
import { Commit } from "./Commit";
import { CommandsOf } from "./CommandsOf";
import { Connection } from "./Connection";
import { EventView } from "./EventView";
import { FILTERS, passes } from "./filters";
import type { Filter } from "./filters";
import { MessageField } from "./MessageField";
import { Path } from "./Path";
import { Question } from "./Question";
import { StopRun } from "./StopRun";

/** One run: its agents, a timeline that grows, and the agent that is picked. */
export function RunView({ runId }: { runId: string }) {
  const timeline = useTimeline(runId);
  const { events, agents, connected, unknown } = timeline;
  const run = useRun(runId);
  useProjectOfPage(run?.project_id ?? null);
  const [chosen, setChosen] = useState<string | null>(null);
  const root = agents.find((agent) => agent.parent_id === null);
  // Until a person picks one it is the agent that works.
  const picked = agents.find((agent) => agent.id === chosen) ?? atWork(agents)[0] ?? root;

  return (
    <section>
      <Path steps={run === null ? [{ label: "Run" }] : stepsTo(run)} />
      <div className="head">
        <div className="grow">
          <h1>{nameOf(run)}</h1>
          {run !== null && <p className="lead asked">{run.task}</p>}
          {run !== null && <AtRemote run={run} />}
        </div>
        {run !== null && <RunChip state={run.state} />}
        {root !== undefined && !hasEnded(root) && <StopRun runId={runId} />}
      </div>
      {unknown ? (
        <p role="alert">The server knows no run with this id.</p>
      ) : (
        <Connection connected={connected} known={events.length > 0} />
      )}
      {picked !== undefined && (
        <Parts timeline={timeline} picked={picked} pick={setChosen} />
      )}
      {picked === undefined && <Events timeline={timeline} />}
    </section>
  );
}

/** What the remote had when the run began. A run without a remote says nothing. */
function AtRemote({ run }: { run: Run }) {
  // A server of an earlier version does not give these fields.
  const { remote_branch: branch, remote_commit: commit } = run;
  if (!branch || !commit) return null;
  return (
    <p className="meta">
      <span>
        The remote had <code className="branch">{branch}</code> at <Commit name={commit} />{" "}
        when the run began
      </span>
    </p>
  );
}

interface PartsProps {
  timeline: Timeline;
  picked: Agent;
  pick: (id: string) => void;
}

/** The three parts of the page. */
function Parts({ timeline, picked, pick }: PartsProps) {
  const { events, agents } = timeline;
  const names = nameAgents(agents);
  const name = names.get(picked.id) ?? "";
  const root = agents.find((agent) => agent.parent_id === null);
  return (
    <div className="three">
      <section className="card pad" aria-label="Agents">
        <h2>Agents</h2>
        <AgentTree agents={agents} picked={picked.id} pick={pick} />
      </section>
      <div className="middle">
        {root !== undefined && root.question !== null && (
          // The key empties the field for the next question.
          <Question
            key={root.question}
            agentId={root.id}
            question={root.question}
          />
        )}
        {agents.map((agent) => (
          <Commands key={agent.id} agent={agent} name={names.get(agent.id) ?? ""} />
        ))}
        <Events timeline={timeline} picked={picked} pick={pick} />
      </div>
      <div className="stack">
        <AgentCard agent={picked} name={name} />
        <CommandsOf events={events.filter((event) => event.agent_id === picked.id)} />
      </div>
    </div>
  );
}

interface EventsProps {
  timeline: Timeline;
  picked?: Agent;
  pick?: (id: string) => void;
}

/** The events under a filter, and the field to write to the agent. */
function Events({ timeline: { events, agents }, picked, pick }: EventsProps) {
  const [filter, setFilter] = useState<Filter>("all");
  const [alone, setAlone] = useState(false);
  const names = nameAgents(agents);
  const results = pairResults(events);
  const checks = pairChecks(events);
  // A result and the check of a command are shown with their call.
  const paired = new Set(
    [...results.values(), ...checks.values()].map((event) => event.position),
  );
  const newest = new Map(events.map((event) => [event.agent_id, event.position]));
  const ended = new Set(agents.filter(hasEnded).map((agent) => agent.id));

  function isShown(event: Event) {
    if (paired.has(event.position) || !passes(event, filter)) return false;
    return !alone || picked === undefined || event.agent_id === picked.id;
  }

  return (
    <>
      <div className="filters">
        {FILTERS.map(([one, label]) => (
          <button
            key={one}
            type="button"
            aria-pressed={one === filter}
            onClick={() => {
              setFilter(one);
            }}
          >
            {label}
          </button>
        ))}
        {picked !== undefined && agents.length > 1 && (
          <button
            type="button"
            aria-pressed={alone}
            onClick={() => {
              // The events stay those of this agent when another one works.
              pick?.(picked.id);
              setAlone(!alone);
            }}
          >
            Only {names.get(picked.id)}
          </button>
        )}
      </div>
      <div className="card">
        <ol className="timeline">
          {events.filter(isShown).map((event) => (
            <EventView
              key={event.position}
              event={event}
              agent={agents.length > 1 ? names.get(event.agent_id) : undefined}
              result={results.get(event.position)}
              check={checks.get(event.position)}
              last={
                event.position === newest.get(event.agent_id) &&
                !ended.has(event.agent_id)
              }
            />
          ))}
        </ol>
        {picked !== undefined && !hasEnded(picked) && (
          <div className="towrite">
            <MessageField agent={picked} name={names.get(picked.id) ?? ""} />
          </div>
        )}
      </div>
    </>
  );
}

function nameOf(run: Run | null): string {
  return run === null || run.place === null ? "Run" : `Run ${String(run.place)}`;
}

/** The way to a run, through its project and its thread when it has them. */
function stepsTo(run: Run) {
  if (run.project_id === null || run.thread_id === null) {
    return [{ label: "Runs without a project", address: RUNS }, { label: "Run" }];
  }
  return [
    { label: "Projects", address: OVERVIEW },
    { label: run.project ?? "", address: projectAddress(run.project_id) },
    { label: run.thread ?? "", address: threadAddress(run.thread_id) },
    { label: nameOf(run) },
  ];
}
