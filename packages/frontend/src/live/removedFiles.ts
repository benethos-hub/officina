// The files of a project that were removed and can still come back.

import { removedPath } from "../api/removedFiles";
import type { RemovedPage } from "../api/removedFiles";
import type { FileSide } from "../api/types";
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
  return useLoaded<RemovedPage>(
    `${removedPath(projectId)}?${asked.toString()}`,
    (change) => change.what === "project" && change.project_id === projectId,
    { read: readSomeRemoved },
  );
}
