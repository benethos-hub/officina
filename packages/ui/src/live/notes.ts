// The notes that the coordinator of a project keeps for its later runs. Each is a point of
// the memory. No other agent reads it.

import { post } from "../api/post";
import type { Point } from "../api/types";
import { read, useLoaded } from "./loaded";
import type { Loaded } from "./loaded";

function pathOf(projectId: string): string {
  return `/api/projects/${encodeURIComponent(projectId)}/notes`;
}

/** The notes in use, the one that was changed last first. */
export function useNotes(projectId: string): Loaded<Point[]> {
  return useLoaded<Point[]>(
    pathOf(projectId),
    (change) => change.what === "memory" && change.project_id === projectId,
    { read: readNotes },
  );
}

/** A server of an earlier version gives notes with a name. They are none for this page. */
async function readNotes(path: string, signal: AbortSignal): Promise<Point[] | null> {
  const notes = await read<Partial<Point>[]>(path, signal);
  return notes?.every((one) => one.id !== undefined) === true ? (notes as Point[]) : null;
}

/**
 * Say whether a point is a note of a coordinator. An agent could once write one for
 * itself. That one lies in its own memory.
 */
export function isNote({ level, kind }: Pick<Point, "level" | "kind">): boolean {
  return level === "thread" && kind === "note";
}

/** The most characters of a note, by the contract of the server. */
export const MAX_NOTE = 8_000;

/** Write a note. Gives its number. */
export async function writeNote(projectId: string, text: string): Promise<number> {
  const answer = await post(pathOf(projectId), { text });
  return ((await answer.json()) as Point).id;
}

/** Take a note back. The coordinator does not get it any more, and an undo brings it back. */
export async function takeNoteBack(number: number) {
  await post(`/api/points/${String(number)}/take-back`, {});
}

/** The server begins with it what it answers a coordinator on a note. */
const ON_NOTE = /^Note (\d+)\b/;

/** The number of the note that an answer to the coordinator is about, if it is about one. */
export function noteIn(answer: string): number | null {
  const [, number] = ON_NOTE.exec(answer) ?? [];
  return number === undefined ? null : Number(number);
}
