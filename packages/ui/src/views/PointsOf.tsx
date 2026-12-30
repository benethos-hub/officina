import { memo } from "react";

import type { Agent, Point } from "../api/types";
import { Fact, Facts } from "../blocks/Card";
import { Chip } from "../blocks/Chip";
import type { Look } from "../blocks/Chip";
import { Unfold, Unfolds } from "../blocks/Unfold";
import { hasEnded } from "./atWork";
import { showHidden } from "./hidden";
import { KindOf } from "./kinds";
import "./memory.css";
import { fateOf, newestOf } from "./ofPoints";
import type { Fate, Known } from "./ofPoints";
import { RestsOn } from "./RestsOn";
import { shortOf } from "./short";
import { StoryOf } from "./StoryOf";
import { TextOfPoint } from "./TextOfPoint";
import "./turn.css";

interface Props {
  agent: Agent;
  /** The agents of its run. */
  agents: Agent[];
  /** The points of all of them. */
  known: Known;
  /** The point that a link led to. */
  led: number | undefined;
}

/** The memory of an agent: what it marked, what it took in and its notes. */
export const PointsOf = memo(function PointsOf({ agent, agents, known, led }: Props) {
  const own = [...known.points.values()].filter((point) => point.agent?.id === agent.id);
  const marked = own.filter((point) => point.made_from === null);
  const takenIn = own.filter((point) => point.made_from !== null && isPlain(point));
  const rest = { agent, known, led };
  return (
    <>
      <OfOneSort
        {...rest}
        title="Points it marked"
        hint={sayWay(agent, marked.filter(isPlain), known)}
        points={marked.filter(isPlain)}
      />
      <OfOneSort
        {...rest}
        title="Points it took in"
        hint={`${sayFrom(takenIn, known)} ${sayWay(agent, takenIn, known)}`}
        points={takenIn}
      />
      <OfOneSort {...rest} title="Findings it got" points={findingsFor(agent, agents, known)} />
      <OfOneSort
        {...rest}
        title="Findings it made"
        hint={
          agent.parent_id === null ? "" : "The agent that gets them says what became of each."
        }
        points={marked.filter((point) => point.kind === "finding")}
      />
      <OfOneSort
        {...rest}
        title="Notes to itself"
        hint="A note helps an agent in a long run. It is not handed on."
        points={marked.filter((point) => point.kind === "note")}
      />
    </>
  );
});

function isPlain({ kind }: Point): boolean {
  return kind !== "finding" && kind !== "note";
}

/**
 * The findings that the agents below handed to an agent. For one that it took in stands
 * its own point, and for any other the one of the agent that made it.
 */
function findingsFor(agent: Agent, agents: Agent[], { points }: Known): Point[] {
  const findings = [...points.values()].filter((point) => point.kind === "finding");
  const taken = findings.filter(
    (point) => point.agent?.id === agent.id && point.made_from !== null,
  );
  const isTaken = new Set(taken.map((point) => point.made_from));
  const below = new Set(
    agents.filter((one) => one.parent_id === agent.id).map((one) => one.id),
  );
  const others = findings.filter(
    ({ id, above, agent: from }) =>
      above !== null && from !== null && below.has(from.id) && !isTaken.has(id),
  );
  return [...taken, ...others];
}

/**
 * Where points of an agent go when it ends. Of the first agent of a run that is known
 * only afterwards, since not every run hands points to a thread.
 */
function sayWay(agent: Agent, points: Point[], { names }: Known): string {
  if (points.some((point) => point.above === "handed_on")) {
    return "When it ended, they went to the thread. Its next run can read them.";
  }
  const above = agent.parent_id === null ? undefined : names.get(agent.parent_id);
  if (above === undefined || !points.some((point) => point.state === "in_use")) return "";
  return hasEnded(agent)
    ? `When it ended, they went to ${above}, the agent above it.`
    : `At its end they go to ${above}, the agent above it.`;
}

/** Say from which agents the points came that an agent took in. */
function sayFrom(points: Point[], known: Known): string {
  const from = points.map(({ made_from: number }) => {
    const id = number === null ? undefined : known.points.get(number)?.agent?.id;
    return (id === undefined ? undefined : known.names.get(id)) ?? "an agent below it";
  });
  return `From ${[...new Set(from)].join(", ")}.`;
}

interface OfOneSortProps {
  title: string;
  hint?: string;
  points: Point[];
  agent: Agent;
  known: Known;
  led: number | undefined;
}

function OfOneSort({ title, hint = "", points, agent, known, led }: OfOneSortProps) {
  if (points.length === 0) return null;
  return (
    <section aria-label={title}>
      <h2>{title}</h2>
      {hint !== "" && <p className="hint">{hint}</p>}
      <Unfolds label={title} tight>
        {points.map((point) => (
          <Unfold
            key={point.id}
            name={<KindOf kind={point.kind} />}
            text={showHidden(lineOf(point))}
            mark={
              point.kind === "finding" ? (
                <OutcomeChip finding={point} known={known} />
              ) : (
                (fateOf(point, known) ?? undefined)
              )
            }
            led={point.id === led}
          >
            {lineOf(point) !== point.text && (
              <p className="quoted">{showHidden(point.text)}</p>
            )}
            <About point={point} known={known} />
            <StoryOf point={point} known={known} agent={agent} />
          </Unfold>
        ))}
      </Unfolds>
    </section>
  );
}

/** What stands in the row of a point. A note can be long. */
function lineOf({ kind, text }: Point): string {
  return kind === "note" ? shortOf(text) : text;
}

const OUTCOMES: Record<NonNullable<Point["outcome"]>, [Look, string]> = {
  open: ["wait", "open"],
  settled: ["ok", "settled"],
  dropped: ["idle", "dropped"],
};

/** An open finding with one of these lies where nobody reads it any more. */
const GONE = new Set<Fate | null>(["taken back", "out of date", "left"]);

/** What became of a finding. */
function OutcomeChip({ finding, known }: { finding: Point; known: Known }) {
  const newest = newestOf(finding, known);
  const fate = fateOf(newest, known);
  if (newest.outcome === "open" && GONE.has(fate)) return <Chip look="idle">{fate}</Chip>;
  const [look, words] = OUTCOMES[newest.outcome ?? "open"];
  return <Chip look={look}>{words}</Chip>;
}

/** What there is to know about a point beside its words. */
function About({ point, known }: { point: Point; known: Known }) {
  return (
    <Facts>
      {point.reason !== "" && <Fact name="Why">{showHidden(point.reason)}</Fact>}
      {point.evidence.length > 0 && (
        <Fact name="Rests on">
          <RestsOn evidence={point.evidence} />
        </Fact>
      )}
      {point.corrects !== null && (
        <Fact name="Puts right">
          <TextOfPoint number={point.corrects} known={known} />
        </Fact>
      )}
      {point.replaced_by !== null && (
        <Fact name="Put right by">
          <TextOfPoint number={point.replaced_by} known={known} />
        </Fact>
      )}
      {/* An agent names a point by its number, as in an answer. */}
      <Fact name="Number">{point.id}</Fact>
    </Facts>
  );
}
