import type { Point, PointStep } from "../api/types";
import { Story, StoryStep } from "../blocks/Story";
import { showHidden } from "./hidden";
import { storyOf } from "./ofPoints";
import type { Known, StepOfStory } from "./ofPoints";
import { Time } from "./Time";

const DONE: Record<PointStep["what"], string> = {
  marked: "marked it",
  written: "wrote it",
  taken_in: "took it in",
  handed_on: "handed it to the thread",
  offered: "offered it to the project",
  reworded: "changed it",
  taken_back: "took it back",
  left: "left it",
  outcome_set: "said what became of it",
  put_to_use: "took it into the memory",
  left_out: "left it out",
  replaced: "put another one in its place",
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

const BY: Record<Exclude<PointStep["by"], "agent">, string> = {
  coordinator: "The coordinator",
  person: "A person",
  server: "The server",
};

/** What was done with a point, from the agent that marked it up to now. */
export function StoryOf({ point, known }: { point: Point; known: Known }) {
  return (
    <Story label="What was done with it">
      {storyOf(point, known).map((one, index) => (
        <StoryStep
          key={index}
          what={
            <>
              {whoDid(one.step, known)} {whatWasDone(one)}
              {one.words !== null && ", in these words"}
            </>
          }
          when={<Time value={one.step.time} />}
        >
          {one.words !== null && <p className="quoted">{showHidden(one.words)}</p>}
          {one.step.reason !== "" && <p className="because">{showHidden(one.step.reason)}</p>}
        </StoryStep>
      ))}
    </Story>
  );
}

function whoDid({ by, agent }: PointStep, { names }: Known): string {
  if (by !== "agent") return BY[by];
  return agent === null ? "An agent" : (names.get(agent.id) ?? agent.type);
}

function whatWasDone({ step, point: { outcome, steps } }: StepOfStory): string {
  // A step does not say which outcome it set. The newest one set the one of today.
  const isNewest = steps.findLast((one) => one.what === "outcome_set") === step;
  return isNewest && outcome !== null ? OUTCOMES[outcome] : DONE[step.what];
}
