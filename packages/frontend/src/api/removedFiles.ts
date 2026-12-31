// The files of a project that were removed and can still come back.

import { post } from "./post";
import type { components } from "./schema";

/** A removed file, with all its versions. */
export type RemovedFile = components["schemas"]["RemovedFile"];
/** Some of them, the last removed first. */
export type RemovedPage = components["schemas"]["RemovedFilePage"];

/** How many days a removed file can come back. */
export const DAYS_TO_COME_BACK = 30;

export function removedPath(projectId: string): string {
  return `/api/projects/${encodeURIComponent(projectId)}/removed-files`;
}

function pathOf(projectId: string, id: string): string {
  return `${removedPath(projectId)}/${encodeURIComponent(id)}`;
}

/** Bring a file back with all its versions. Without a name it keeps the one it had. */
export async function bringBack(projectId: string, id: string, name?: string) {
  await post(`${pathOf(projectId, id)}/bring-back`, name === undefined ? undefined : { name });
}

/** Remove a file for good, before its days are over. */
export async function removeForGood(projectId: string, id: string) {
  await post(pathOf(projectId, id), undefined, "DELETE");
}
