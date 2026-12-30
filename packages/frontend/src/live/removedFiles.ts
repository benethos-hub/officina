// The files of a project that were removed and can still come back.

import { removedPath } from "../api/removedFiles";
import type { RemovedPage } from "../api/removedFiles";
import type { Change, FileSide } from "../api/types";
import { useLoaded } from "./loaded";
import type { Loaded } from "./loaded";
import { readSomeRemoved } from "./pages";

/**
 * The removed files of one side whose names hold the words, and at least `most` when there
 * are as many. They change with their project.
 */
export function useRemovedFiles(
  projectId: string,
  side: FileSide,
  text: string,
  most: number,
): Loaded<RemovedPage> {
  const asked = new URLSearchParams({ belongs_to: side });
  if (text !== "") asked.set("text", text);
  asked.set("most", String(most));
  const path = `${removedPath(projectId)}?${asked.toString()}`;
  return useLoaded<RemovedPage>(path, ofProject(projectId), { read: readSomeRemoved });
}

/**
 * Whether a file that is removed now can come back. A server of an earlier version keeps no
 * removed file. As long as nobody knows, this says no.
 */
export function useComesBack(projectId: string): boolean {
  // The least that the server gives is one file.
  const path = `${removedPath(projectId)}?most=1`;
  return useLoaded<RemovedPage>(path, ofProject(projectId)).data !== null;
}

function ofProject(projectId: string) {
  return (change: Change) => change.what === "project" && change.project_id === projectId;
}
