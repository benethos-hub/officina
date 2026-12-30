// The runs of the server.

import { post } from "../api/post";
import type { Change, Run } from "../api/types";
import { useLoaded } from "./loaded";

/** Ask the server to start a run for a task, without a project. */
export async function startRun(task: string): Promise<Run> {
  const answer = await post("/api/runs", { task });
  return (await answer.json()) as Run;
}

function isRun(change: Change): boolean {
  return change.what === "run";
}

function isRunAlone(change: Change): boolean {
  return isRun(change) && change.project_id === null;
}

/** The runs without a project, the newest first, or null before the first load. */
export function useRunsAlone(): Run[] | null {
  return useLoaded<Run[]>("/api/runs?alone=true", isRunAlone).data;
}

/** The runs that work now, or begin next, from all projects. */
export function useRunsAtWork(): Run[] | null {
  return useLoaded<Run[]>("/api/runs?at_work=true", isRun).data;
}

/** One run, or null before the first load. */
export function useRun(id: string): Run | null {
  return useLoaded<Run>(
    `/api/runs/${encodeURIComponent(id)}`,
    (change) => change.run_id === id,
  ).data;
}
