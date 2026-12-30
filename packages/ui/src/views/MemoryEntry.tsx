import type { Point } from "../api/types";
import { Unfold } from "../blocks/Unfold";
import { usePoint } from "../live/points";
import { AboutPoint } from "./AboutPoint";
import { FoundBy } from "./FoundBy";
import { showHidden } from "./hidden";
import { KindOf } from "./kinds";
import "./memory.css";
import { knownOf } from "./ofPoints";
import { StoryOf } from "./StoryOf";
import { Time } from "./Time";

/** One entry of the memory. It opens to why it is there and how it got here. */
export function MemoryEntry({ entry }: { entry: Point }) {
  return (
    <Unfold
      name={<KindOf kind={entry.kind} />}
      text={showHidden(entry.text)}
      about={<About entry={entry} />}
      onDemand
    >
      <Opened entry={entry} />
    </Unfold>
  );
}

/** The line below an entry. One that lost its place or was not taken in says why. */
function About({ entry }: { entry: Point }) {
  const { state, steps } = entry;
  // What was done has the name of the state that it led to.
  const step = steps.findLast(
    ({ what }) => what === state || (state === "out_of_date" && what === "replaced"),
  );
  const reason = step === undefined ? "" : showHidden(step.reason);
  if (step?.what === "replaced") return "Out of date: another one took its place.";
  if (state === "out_of_date") {
    // The server takes an offer back by itself and gives no reason.
    return `Out of date: ${reason === "" ? "a later run of its thread put it right." : reason}`;
  }
  if (state === "blocked") {
    const by = step?.by === "server" ? "the server" : "a person";
    return `Blocked by ${by}${reason === "" ? "." : `: ${reason}`}`;
  }
  if (state === "left_out" && reason !== "") return `Left out: ${reason}`;
  return <Origin entry={entry} />;
}

/** An entry can speak of work that nobody finds in the project. */
const WORK_MISSING: Record<NonNullable<Point["work_missing"]>, string> = {
  not_in: "Its result is not brought in yet.",
  given_up: "It was given up, so its work is not part of the project.",
};

/** Where an entry comes from and when, in one line without a link. */
function Origin({ entry }: { entry: Point }) {
  const { found_by: who, steps, created_at: at, work_missing: missing } = entry;
  // What the coordinator marks itself is handed on. What a thread marks is offered.
  const inConsole = steps[0]?.what === "handed_on";
  const from =
    who === null
      ? "Written by a person"
      : inConsole
        ? "From the console"
        : `From the thread ${showHidden(who.thread ?? "")}`;
  return (
    <>
      {from}, <Time value={at} />
      {missing !== null && `. ${WORK_MISSING[missing]}`}
    </>
  );
}

/** What there is to know about an entry. What it was made from is loaded first. */
function Opened({ entry }: { entry: Point }) {
  const originals = usePoint(entry.id)?.originals;
  const known = knownOf([entry, ...(originals ?? [])], []);
  return (
    <AboutPoint
      point={entry}
      known={known}
      story={originals !== undefined && <StoryOf point={entry} known={known} />}
    >
      {entry.found_by !== null && (
        <FoundBy
          name="Marked by"
          who={entry.found_by}
          original={originals?.at(-1)?.id ?? null}
          withThread
        />
      )}
    </AboutPoint>
  );
}
