import type { Point } from "../api/types";
import { showHidden } from "./hidden";
import { isOfConsole, lastChange } from "./ofPoints";
import { Time } from "./Time";

/** A point can speak of work that nobody finds in the project. */
const WORK_MISSING: Record<NonNullable<Point["work_missing"]>, string> = {
  not_in: "Its result is not brought in yet.",
  given_up: "It was given up, so its work is not part of the project.",
};

/** Where a point of a project comes from, and its two dates, in one line without a link. */
export function Origin({ point }: { point: Point }) {
  const { found_by: who, created_at: at, work_missing: missing } = point;
  const from =
    who === null
      ? "Written by a person"
      : isOfConsole(point)
        ? "From the console"
        : `From the thread ${showHidden(who.thread ?? "")}`;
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
