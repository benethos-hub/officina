// The points of the memory.

import type { Event, Point, PointWithOriginals } from "../api/types";
import { useLoaded } from "./loaded";
import type { Loaded } from "./loaded";
import { readPoints } from "./pages";

/** The tools with which an agent does something to a point. */
const CHANGING = new Set([
  "mark_point",
  "change_point",
  "take_back_point",
  "take_in_point",
  "leave_points",
  "set_outcome",
  "mark_out_of_date",
  "ask_about_point",
]);

/** The tools with which an agent only reads. */
const READING = new Set(["search_memory", "list_points", "read_point", "read_child"]);

/**
 * The tools for notes alone. A note is no point of a run. The last three are of the time
 * when a note had a name.
 */
const OF_NOTES = new Set(["write_note", "list_notes", "read_note", "remove_note"]);

/** Say whether a tool is one of the memory. */
export function isOfMemory(tool: string): boolean {
  return CHANGING.has(tool) || READING.has(tool) || OF_NOTES.has(tool);
}

/**
 * The points of all agents of a run, the oldest first. Null before the first load, and
 * for good at a server that is older than they are.
 *
 * The server tells no change of a point. The events of the run say that there was one.
 */
export function usePointsOfRun(runId: string, events: Event[]): Point[] | null {
  return useLoaded<Point[]>(
    `/api/runs/${encodeURIComponent(runId)}/points`,
    (change) => change.run_id === runId,
    { stand: newestChange(events), read: readPoints },
  ).data;
}

/**
 * The points of a thread, the oldest first, or null as above. A run leaves its points
 * there when it ends.
 */
export function usePointsOfThread(threadId: string): Point[] | null {
  return useLoaded<Point[]>(
    `/api/threads/${encodeURIComponent(threadId)}/points`,
    (change) => change.what === "run" && change.thread_id === threadId,
    { read: readPoints },
  ).data;
}

/**
 * One point. With its project it is loaded again when the memory there changes, as on a
 * page where a person decides on it.
 */
export function usePoint(
  number: number,
  projectId?: string,
): Loaded<PointWithOriginals> {
  return useLoaded<PointWithOriginals>(
    `/api/points/${String(number)}`,
    (change) =>
      projectId !== undefined &&
      change.what === "memory" &&
      change.project_id === projectId,
  );
}

/** The position of the newest event after which a point can be another than before. */
function newestChange(events: Event[]): number {
  const newest = events.findLast(
    (event) =>
      (event.kind === "tool_returned" && CHANGING.has(event.data.tool)) ||
      // At its end an agent hands its points up.
      event.kind === "agent_finished" ||
      event.kind === "agent_failed",
  );
  return newest?.position ?? 0;
}
