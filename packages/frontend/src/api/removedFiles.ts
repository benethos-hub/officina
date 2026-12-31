// The files of a project that were removed and can still come back.
//
// The description of the API does not hold these requests yet. Their form stands here
// alone until it does.

import { post } from "./post";
import type { FileSide } from "./types";

/** A removed file, with all its versions. */
export interface RemovedFile {
  id: string;
  name: string;
  kind: string;
  belongs_to: FileSide;
  /** The bytes of the newest version. */
  size: number;
  /** How many versions it has. */
  versions: number;
  removed_at: string;
  /** From then on nobody can bring it back. */
  gone_at: string;
  /** Meanwhile another file has its name. */
  name_taken: boolean;
}

/** Some of them, the last removed first. */
export interface RemovedPage {
  files: RemovedFile[];
  /** The server has others behind these. */
  more: boolean;
  /** How many fit the request. */
  total: number;
}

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
