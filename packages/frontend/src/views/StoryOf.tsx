import type { ReactNode } from "react";

import type { Agent, Point, PointStep } from "../api/types";
import { Fold } from "../blocks/Fold";
import { Link } from "../blocks/Link";
import { Story, StoryStep } from "../blocks/Story";
import { newestDecision } from "../live/memory";
import { pointAddress, pointOfThread, runAddress } from "./address";
import { showHidden } from "./hidden";
import { sayAbove, storyOf } from "./ofPoints";
import type { Known, StepOfStory } from "./ofPoints";
import { usePersons } from "./persons";
import { isLong, withLines } from "./TextOfRun";
import { Time } from "./Time";

const DONE: Record<Exclude<PointStep["what"], "handed_on">, string> = {
  marked: "marked it",
  written: "wrote it",
  taken_in: "took it in",
  offered: "offered it to the project",
  reworded: "changed it",
  taken_back: "took it back",
  left: "left it",
  outcome_set: "said what became of it",
  put_to_use: "took it into the memory",
  left_out: "left it out",
  replaced: "put another one in its place",
  out_of_date: "said that it does not hold any more",
  blocked: "blocked it",
  pinned: "pinned it",
  unpinned: "took the pin off",
  asked: "asked a person",
  undone: "took the last decision back",
  original_removed: "removed its original",
};

const OUTCOMES: Record<NonNullable<Point["outcome"]>, string> = {
  open: "left it open",
  settled: "settled it",
  dropped: "dropped it",
};

const BY: Record<Exclude<PointStep["by"], "agent" | "person">, string> = {
  coordinator: "The coordinator",
  server: "The server",
};

interface Props {
  point: Point;
  known: Known;
  /** The agent whose points the page shows. A way leads to the points of others. */
  agent?: Agent;
  /** A button at the newest decision on the point, to take it back. */
  undo?: ReactNode;
}

/** What was done with a point, from the agent that marked it up to now. */
export function StoryOf({ point, known, agent, undo }: Props) {
  return (
    <Story label="What was done with it">
      {storyOf(point, known).map((one, index) => (
        <StoryStep
          key={index}
          what={
            <>
              <Who one={one} known={known} agent={agent} /> <What one={one} known={known} />
              {one.words !== null && ", in these words"}
            </>
          }
          when={<Time value={one.step.time} />}
          tools={one.step === newestDecision(point) && undo}
        >
          {one.words !== null && <Words point={point} words={one.words} />}
          {one.step.reason !== "" && <p className="because">{showHidden(one.step.reason)}</p>}
        </StoryStep>
      ))}
    </Story>
  );
}

/** The words of an earlier time. Those of a note can be long, and it can have many of them. */
function Words({ point: { kind }, words }: { point: Point; words: string }) {
  const quoted = <p className="quoted">{showHidden(words)}</p>;
  if (kind !== "note" || !isLong(words)) return quoted;
  return <Fold summary={withLines("The words", words)}>{quoted}</Fold>;
}

interface WhoProps {
  one: StepOfStory;
  known: Known;
  agent: Agent | undefined;
}

/**
 * Who did it. An agent that has a point of its own for it leads there, and the
 * coordinator to the run in which it decided.
 */
function Who({ one: { step, point }, known, agent }: WhoProps) {
  const { first } = usePersons();
  if (step.by === "coordinator" && step.run_id !== null) {
    return <Link href={runAddress(step.run_id)}>{BY.coordinator}</Link>;
  }
  if (step.by === "person") return first(step.by_user);
  if (step.by !== "agent") return BY[step.by];
  if (step.agent === null) return "An agent";
  const { id, type, run_id: run } = step.agent;
  const name = known.names.get(id) ?? type;
  if (id === agent?.id || id !== point.agent?.id) return name;
  return <Link href={pointAddress(run, point.id)}>{name}</Link>;
}

/** What was done. A point that went to the thread leads to the one that it became there. */
function What({ one: { step, point }, known }: Omit<WhoProps, "agent">) {
  const { outcome, steps, thread_id: thread, taken_in_as: entry } = point;
  if (step.what === "handed_on") {
    const above = sayAbove(known);
    if (known.inConsole || thread === null || entry === null) return `handed it to ${above}`;
    return (
      <>
        handed it to <Link href={pointOfThread(thread, entry)}>{above}</Link>
      </>
    );
  }
  // A step does not say which outcome it set. The newest one set the one of today.
  const isNewest = steps.findLast((one) => one.what === "outcome_set") === step;
  return isNewest && outcome !== null ? OUTCOMES[outcome] : DONE[step.what];
}
