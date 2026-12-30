import type { Point } from "../api/types";
import { showHidden } from "./hidden";
import { Time } from "./Time";

/** A point can speak of work that nobody finds in the project. */
const WORK_MISSING: Record<NonNullable<Point["work_missing"]>, string> = {
  not_in: "Its result is not brought in yet.",
  given_up: "It was given up, so its work is not part of the project.",
};

/** Where a point of a project comes from and when, in one line without a link. */
export function Origin({ point }: { point: Point }) {
  const { found_by: who, steps, created_at: at, work_missing: missing } = point;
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
