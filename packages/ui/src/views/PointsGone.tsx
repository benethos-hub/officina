import type { ReactNode } from "react";

import type { Event, Point, Project } from "../api/types";
import { Chip } from "../blocks/Chip";
import type { Look } from "../blocks/Chip";
import { Fold } from "../blocks/Fold";
import { canChangeMemory } from "../live/memory";
import { usePoint, usePointsOfRun } from "../live/points";
import { showHidden } from "./hidden";
import { KindOf } from "./kinds";
import { LinkToEntry } from "./LinkToPoint";
import "./memory.css";
import { pointActsIn } from "./pointActs";
import type { PointAct } from "./pointActs";

/** How it stands at the point, and how it is counted. The parts stand in this order. */
const WORDS: Record<PointAct["did"], [Look, string, string]> = {
  taken_in: ["ok", "taken in", "taken into the memory"],
  marked: ["ok", "its own", "of its own"],
  left_out: ["idle", "left out", "left out"],
  asked: ["wait", "asked you", "asked you"],
  out_of_date: ["idle", "out of date", "out of date"],
};

interface Props {
  events: Event[];
  runId: string;
  project: Project;
}

/** What the coordinator did with the points of the memory in a run, as a line that opens. */
export function PointsGone({ events, runId, project }: Props) {
  const acts = pointActsIn(events);
  if (acts.length === 0) return null;
  return (
    <Fold summary={count(acts)} onDemand>
      <ul className="acts" aria-label="What became of the points">
        {acts.map((act) =>
          act.did === "marked" ? (
            <Own key={act.number} act={act} runId={runId} events={events} />
          ) : (
            <OfProject key={act.number} act={act} projectId={project.id} />
          ),
        )}
      </ul>
      {canChangeMemory(project) && (
        <p className="hint">You can change each of these decisions at its entry.</p>
      )}
    </Fold>
  );
}

function count(acts: PointAct[]): string {
  const parts = Object.entries(WORDS).flatMap(([did, [, , words]]) => {
    const many = acts.filter((act) => act.did === did).length;
    if (many === 0) return [];
    return [acts.length === 1 ? words : `${String(many)} ${words}`];
  });
  return `${acts.length === 1 ? "1 point" : `${String(acts.length)} points`}: ${parts.join(", ")}`;
}

/** What a thread offered, or an entry. The call names its number alone. */
function OfProject({ act, projectId }: { act: PointAct; projectId: string }) {
  const { data: point } = usePoint(act.number);
  return (
    <Line act={act} kind={point?.kind ?? null} text={act.text ?? point?.text ?? null}>
      <LinkToEntry projectId={projectId} number={act.number} />
    </Line>
  );
}

/** What the coordinator marked itself. The project gets it when the run ends. */
function Own({ act, runId, events }: { act: PointAct; runId: string; events: Event[] }) {
  const own = usePointsOfRun(runId, events)?.find((one) => one.id === act.number);
  const entry = own?.taken_in_as ?? null;
  const project = own?.project_id ?? null;
  return (
    <Line act={act} kind={act.kind} text={act.text}>
      {entry !== null && project !== null && (
        <LinkToEntry projectId={project} number={entry} />
      )}
    </Line>
  );
}

interface LineProps {
  act: PointAct;
  /** Null as long as it is not known. */
  kind: Point["kind"] | null;
  text: string | null;
  /** The way to the entry. */
  children: ReactNode;
}

function Line({ act, kind, text, children }: LineProps) {
  const [look, words] = WORDS[act.did];
  return (
    <li className="pointline">
      <Chip look={look}>{words}</Chip>
      <span>
        {kind !== null && <KindOf kind={kind} />}
        {text !== null && `${showHidden(text)} `}
        {children !== false && <small className="aside">({children})</small>}
        {act.reason !== null && <span className="because">{showHidden(act.reason)}</span>}
      </span>
    </li>
  );
}
