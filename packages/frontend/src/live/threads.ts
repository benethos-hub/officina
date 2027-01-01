// One thread and the line of its runs.

import { post } from "../api/post";
import type { Change, RunOfThread, Thread } from "../api/types";
import { useLoaded } from "./loaded";
import type { Loaded } from "./loaded";

function pathOf(id: string): string {
  return `/api/threads/${encodeURIComponent(id)}`;
}

export function useThread(id: string): Loaded<Thread> {
  // The end of a run can hold the line or give the thread a branch.
  return useLoaded<Thread>(pathOf(id), (change: Change) => change.thread_id === id);
}

/** What a thread is for, or null before that is known. It stays the same for good. */
export function useKindOf(id: string | null): Thread["kind"] | null {
  const path = id === null ? null : pathOf(id);
  return useLoaded<Thread>(path, () => false).data?.kind ?? null;
}

/**
 * The runs of a thread in the order of its line, or null before the first load.
 *
 * They hold the files that they saved. A new one arrives as a change of the project.
 */
export function useRunsOfThread(id: string, projectId: string): RunOfThread[] | null {
  return useLoaded<RunOfThread[]>(
    `${pathOf(id)}/runs`,
    (change: Change) =>
      change.thread_id === id ||
      (change.what === "project" && change.project_id === projectId),
  ).data;
}

/**
 * Enter a task at the end of the line. A line that is held can go on with it. `files`
 * are the ids of the files that go with the task.
 */
export async function enterTask(
  id: string,
  task: string,
  letLineGoOn: boolean,
  files: string[] = [],
) {
  const body = { task, let_line_go_on: letLineGoOn };
  await post(`${pathOf(id)}/runs`, files.length === 0 ? body : { ...body, attachments: files });
}

export async function letLineGoOn(id: string) {
  await post(`${pathOf(id)}/go-on`);
}

/**
 * Close a thread. With the result taken, a worker brings it into the start of
 * the project, where the project moves its start.
 */
export async function closeThread(id: string, takeResult: boolean) {
  await post(`${pathOf(id)}/close`, { take_result: takeResult });
}

/** Open a closed thread again, so that it takes further tasks. */
export async function openAgain(id: string) {
  await post(`${pathOf(id)}/reopen`);
}

/**
 * Bring the result of a thread into the start of the project, for the first time or
 * once more. A thread that is open again since its result stayed out is closed with it.
 */
export async function bringIn(id: string) {
  await post(`${pathOf(id)}/bring-in`);
}

/** Leave a result that did not arrive on the branch of its thread. */
export async function leaveResult(id: string) {
  await post(`${pathOf(id)}/leave-result`);
}

/** Take a run that waits out of its line. */
export async function takeOut(runId: string) {
  await post(`/api/runs/${encodeURIComponent(runId)}/take-out`);
}
