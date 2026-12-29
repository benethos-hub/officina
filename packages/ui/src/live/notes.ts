// The notes that the coordinator of a project keeps for its later runs.

import { post } from "../api/post";
import type { Note } from "../api/types";
import { useLoaded } from "./loaded";

function pathOf(projectId: string): string {
  return `/api/projects/${encodeURIComponent(projectId)}/notes`;
}

/** The notes in the order of their names, or null before the first load. */
export function useNotes(projectId: string): Note[] | null {
  // They belong to the console, so the server says that this thread changed.
  return useLoaded<Note[]>(
    pathOf(projectId),
    (change) => change.what === "thread" && change.project_id === projectId,
  ).data;
}

/** The most characters of a note, by the contract of the server. */
export const MAX_NOTE = 8_000;

/** Write a note, in place of one with the same name. */
export async function writeNote(projectId: string, name: string, text: string) {
  await post(`${pathOf(projectId)}/${encodeURIComponent(name)}`, { text }, "PUT");
}

export async function removeNote(projectId: string, name: string) {
  const path = `${pathOf(projectId)}/${encodeURIComponent(name)}`;
  await post(path, undefined, "DELETE");
}
