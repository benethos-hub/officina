import { memo } from "react";

import type { Agent, Point } from "../api/types";
import { AboutPoint } from "./AboutPoint";
import { hasEnded } from "./atWork";
import { ListOfPoints } from "./ListOfPoints";
import { fateOf } from "./ofPoints";
import type { Known } from "./ofPoints";
import { StoryOf } from "./StoryOf";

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
  const rest = {
    known,
    led,
    mark: (point: Point) => fateOf(point, known) ?? undefined,
    children: (point: Point) => (
      <>
        <AboutPoint point={point} known={known} />
        <StoryOf point={point} known={known} agent={agent} />
      </>
    ),
  };
  return (
    <>
      <ListOfPoints
        {...rest}
        title="Points it marked"
        hint={sayWay(agent, marked.filter(isPlain), known)}
        points={marked.filter(isPlain)}
      />
      <ListOfPoints
        {...rest}
        title="Points it took in"
        hint={`${sayFrom(takenIn, known)} ${sayWay(agent, takenIn, known)}`}
        points={takenIn}
      />
      <ListOfPoints
        {...rest}
        title="Findings it got"
        points={findingsFor(agent, agents, known)}
      />
      <ListOfPoints
        {...rest}
        title="Findings it made"
        hint={
          agent.parent_id === null ? "" : "The agent that gets them says what became of each."
        }
        points={marked.filter((point) => point.kind === "finding")}
      />
      <ListOfPoints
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
