import type { Point } from "../api/types";
import { Unfold } from "../blocks/Unfold";
import { usePoint } from "../live/points";
import { AboutPoint } from "./AboutPoint";
import { FoundBy } from "./FoundBy";
import { showHidden } from "./hidden";
import { KindOf } from "./kinds";
import "./memory.css";
import { knownOf } from "./ofPoints";
import { Origin } from "./Origin";
import { StoryOf } from "./StoryOf";

/** One entry of the memory. It opens to why it is there and how it got here. */
export function MemoryEntry({ entry }: { entry: Point }) {
  return (
    <Unfold
      name={<KindOf kind={entry.kind} />}
      text={showHidden(entry.text)}
      about={<About entry={entry} />}
      mark={
        entry.pinned && entry.characters !== null
          ? `${entry.characters.toLocaleString()} characters`
          : undefined
      }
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
  return <Origin point={entry} />;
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
