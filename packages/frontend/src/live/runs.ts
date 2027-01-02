// The runs of the server.

import type { Change, Run } from "../api/types";
import { useLoaded } from "./loaded";
import type { Loaded } from "./loaded";

function isRun(change: Change): boolean {
  return change.what === "run";
}

/** The runs that work now, or begin next, from all projects. */
export function useRunsAtWork(): Run[] | null {
  return useLoadedRunsAtWork().data;
}

/** The same with whether the server has the request. */
export function useLoadedRunsAtWork(): Loaded<Run[]> {
  return useLoaded<Run[]>("/api/runs?at_work=true", isRun);
}

/** One run, or null before the first load. */
export function useRun(id: string): Run | null {
  return useLoaded<Run>(
    `/api/runs/${encodeURIComponent(id)}`,
    (change) => change.run_id === id,
  ).data;
}
