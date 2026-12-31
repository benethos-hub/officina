// Entries of a made-up memory, for the tests of its pages.

import type { Point, PointStep } from "../api/types";
import { aPoint } from "../live/fakeServer";

export const ENGINEER = {
  id: "engineer",
  type: "engineer",
  run_id: "run-2",
  place: 2,
  thread_id: "report",
  thread: "Monthly report",
};

export function step(
  what: PointStep["what"],
  by: PointStep["by"],
  minute: number,
  changes: Partial<PointStep> = {},
): PointStep {
  return {
    decision: `${what} at ${String(minute)}`,
    what,
    by,
    by_user: null,
    agent: null,
    run_id: null,
    reason: "",
    words_before: null,
    time: `2026-01-02T03:${String(minute).padStart(2, "0")}:00Z`,
    ...changes,
  };
}

/** A point that a thread offered to the project and that the coordinator took in. */
export function anEntry(id: number, changes: Partial<Point> = {}): Point {
  return aPoint(id, {
    level: "project",
    thread_id: "report",
    agent: null,
    found_by: ENGINEER,
    made_from: id - 1,
    steps: [step("offered", "server", 10), step("put_to_use", "coordinator", 12)],
    ...changes,
  });
}

const COORDINATOR = {
  id: "coordinator",
  type: "coordinator",
  run_id: "talk-1",
  place: 1,
  thread_id: "talk",
  thread: "Console",
};

/** A note that the coordinator of a project wrote in the first run of its console. */
export function aNote(id: number, text: string, changes: Partial<Point> = {}): Point {
  return aPoint(id, {
    level: "thread",
    thread_id: "talk",
    agent: null,
    found_by: COORDINATOR,
    kind: "note",
    text,
    steps: [step("written", "coordinator", 10, { run_id: "talk-1" })],
    ...changes,
  });
}
