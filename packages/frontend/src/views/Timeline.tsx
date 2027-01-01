import { useState } from "react";

import type { Agent, Event, Run } from "../api/types";
import { Picks } from "../blocks/Filters";
import { History, Said } from "../blocks/History";
import { None, Tools } from "../blocks/Page";
import {
  keptBy,
  purposesIn,
  sizesBehindMarks,
  summariesInMarks,
} from "../live/compaction";
import type { AgentCompacted, Entry } from "../live/compaction";
import {
  answersAtEnd,
  pairChecks,
  pairLoads,
  pairResults,
  whoEndedPauses,
} from "../live/events";
import type { Timeline as Followed } from "../live/events";
import { hasEnded } from "./atWork";
import { EventView } from "./EventView";
import { FILTERS, isMemoryCall, passes } from "./filters";
import type { Filter } from "./filters";
import { sayHanded } from "./ofPoints";
import type { Known } from "./ofPoints";
import { MarkOfAgent, markId } from "./MarkOfAgent";
import { inParts } from "./parts";
import { usePersons } from "./persons";
import { Time } from "./Time";

interface Props {
  timeline: Followed;
  /** Null before the server said what the run is. */
  run: Run | null;
  /** The memory of its agents, and their names. */
  known: Known;
  picked: Agent | undefined;
  pick: (id: string) => void;
}

/** The events of a run under its filters. The newest stands at the end. */
export function Timeline({ timeline: { events, agents }, ...rest }: Props) {
  const { run, known, picked, pick } = rest;
  const [filter, setFilter] = useState<Filter>("all");
  const [alone, setAlone] = useState(false);
  const { names } = known;
  const results = pairResults(events);
  const checks = pairChecks(events);
  const loads = pairLoads(events);
  // A result, the check of a command and the load of a skill are shown with their call.
  const paired = new Set(
    [...results.values(), ...checks.values(), ...loads.values()].map(
      (event) => event.position,
    ),
  );
  const atEnd = answersAtEnd(events);
  const purposes = purposesIn(events);
  const inMarks = summariesInMarks(events, purposes);
  const behind = sizesBehindMarks(events, purposes);
  const enders = whoEndedPauses(events, agents);
  const newest = new Map(events.map((event) => [event.agent_id, event.position]));
  const ended = new Set(agents.filter(hasEnded).map((agent) => agent.id));

  function handedBy(id: string) {
    const agent = agents.find((one) => one.id === id);
    return agent === undefined ? null : sayHanded(agent, known);
  }

  function isShown(event: Event) {
    if (paired.has(event.position) || !passes(event, filter)) return false;
    return !alone || picked === undefined || event.agent_id === picked.id;
  }

  const shown = events.filter(isShown);
  // The first event of a run holds its task. Until then the page shows it here.
  const begun = events.length > 0;
  return (
    <>
      {begun && (
        <Tools slim>
          <Picks
            label="Kind"
            choices={FILTERS.map(([value, label]) => ({ value, label }))}
            picked={filter}
            pick={setFilter}
          />
          {picked !== undefined && agents.length > 1 && (
            <Picks
              label="Agent"
              choices={[{ value: "only", label: `Only ${names.get(picked.id) ?? ""}` }]}
              picked={alone ? "only" : null}
              pick={() => {
                // The events stay those of this agent when another one works.
                pick(picked.id);
                setAlone(true);
              }}
              letGo={() => {
                setAlone(false);
              }}
            />
          )}
        </Tools>
      )}
      <History label="The timeline of the run">
        {!begun && run !== null && (
          <Task run={run} isRead={agents.some((agent) => agent.turn > 0)} />
        )}
        {betweenMarks(shown).map((piece) =>
          "mark" in piece ? (
            <div key={piece.mark.position} id={markId(piece.mark.position)}>
              <MarkOfAgent
                mark={piece.mark}
                name={(agents.length > 1 && names.get(piece.mark.agent_id)) || "The agent"}
                after={behind.get(piece.mark.position)}
                kept={keptBy(piece.mark, events)}
                points={known.points}
              />
            </div>
          ) : (
            <div key={piece.entries[0]?.position} className="card timeline">
              {inParts(piece.entries).map(([part, entries]) => (
                <ol key={part} className="part">
                  {entries.map((event) => (
                    <EventView
                      key={event.position}
                      event={event}
                      agent={agents.length > 1 ? names.get(event.agent_id) : undefined}
                      result={results.get(event.position)}
                      check={checks.get(event.position)}
                      load={loads.get(event.position)}
                      last={
                        event.position === newest.get(event.agent_id) &&
                        !ended.has(event.agent_id)
                      }
                      isResult={atEnd.has(event.position)}
                      known={isMemoryCall(event) ? known : undefined}
                      handed={event.kind === "agent_finished" ? handedBy(event.agent_id) : null}
                      purpose={purposes.get(event.position)}
                      inMark={inMarks.has(event.position)}
                      endedBy={enders.get(event.position)}
                    />
                  ))}
                </ol>
              ))}
            </div>
          ),
        )}
        {begun && shown.every((event) => event.kind === "agent_compacted") && (
          <None>No entry fits.</None>
        )}
      </History>
    </>
  );
}

type Piece = { mark: AgentCompacted } | { entries: Entry[] };

/** Split the entries at each mark. A mark stands between two cards. */
function betweenMarks(events: Event[]): Piece[] {
  const pieces: Piece[] = [];
  for (const event of events) {
    const last = pieces.at(-1);
    if (event.kind === "agent_compacted") pieces.push({ mark: event });
    else if (last !== undefined && "entries" in last) last.entries.push(event);
    else pieces.push({ entries: [event] });
  }
  return pieces;
}

interface TaskProps {
  run: Run;
  /** An agent began to work. Its events are on their way. */
  isRead: boolean;
}

/** The task of a run that has not begun. Later the timeline holds it. */
function Task({ run, isRead }: TaskProps) {
  const { inside, isOther } = usePersons();
  const byOther = isOther(run.entered_by_user);
  return (
    <>
      <Said
        side={byOther ? "theirs" : "mine"}
        who={
          <>
            Task{byOther && ` from ${inside(run.entered_by_user)}`}, <Time value={run.opened_at} />
          </>
        }
      >
        {run.task}
      </Said>
      {run.state === "waiting" && (
        <None>The task stands here until the run begins. Then the timeline holds it.</None>
      )}
      {run.state === "stopped" && !isRead && (
        <None>The run ended before it began. No agent read the task.</None>
      )}
    </>
  );
}
