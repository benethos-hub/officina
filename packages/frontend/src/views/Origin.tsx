import type { Point } from "../api/types";
import { showHidden } from "./hidden";
import { isOfConsole, lastChange } from "./ofPoints";
import { usePersons } from "./persons";
import { Time } from "./Time";

/** A point can speak of work that nobody finds in the project. */
const WORK_MISSING: Record<NonNullable<Point["work_missing"]>, string> = {
  not_in: "Its result is not brought in yet.",
  given_up: "It was closed without its result, so its work is not part of the project.",
};

/** Where a point of a project comes from, and its two dates, in one line without a link. */
export function Origin({ point }: { point: Point }) {
  const { inside } = usePersons();
  const { found_by: who, created_at: at, work_missing: missing } = point;
  const from =
    who === null
      ? `Written by ${inside(writerOf(point))}`
      : isOfConsole(point)
        ? "From the console"
        : `From the thread ${showHidden(who.thread)}`;
  const changed = lastChange(point);
  return (
    <>
      {from}, <Time value={at} />
      {changed !== null && (
        <>
          , changed <Time value={changed} />
        </>
      )}
      {missing !== null && `. ${WORK_MISSING[missing]}`}
    </>
  );
}

/** Who wrote an entry that no agent found. The list of its steps holds that. */
function writerOf({ steps }: Point) {
  return steps.find((step) => step.what === "written")?.by_user;
}
