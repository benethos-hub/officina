// The memory of a project: the points that its threads offered to it.

import { directoryPath } from "../api/directory";
import type { Directory } from "../api/directory";
import { post } from "../api/post";
import type {
  EntryChange,
  MemoryArchive,
  NewEntry,
  Point,
  PointDecision,
  PointPage,
  PointStep,
  Project,
} from "../api/types";
import { useLoaded } from "./loaded";
import type { Loaded, Options } from "./loaded";
import { readEntries, readSomePoints } from "./pages";

/** The most characters of an entry, and of the reason for a decision. */
export const MAX_POINT = 600;
export const MAX_REASON = 400;
/** The most characters of the line that says when an agent needs an entry. */
export const MAX_LINE = 120;

/**
 * Whether a person can write into the memory of a project. An archived project takes
 * nothing, and a server of an earlier version has no such requests.
 */
export function canChangeMemory({ archived_at: archived, pinned_size: size }: Project) {
  return archived == null && size !== undefined;
}

function pathOfPoints(projectId: string): string {
  return `/api/projects/${encodeURIComponent(projectId)}/points`;
}

function pathOf(number: number): string {
  return `/api/points/${String(number)}`;
}

/** Take an offered point into the memory of its project, or leave it out. */
export async function decideOnPoint(number: number, decision: PointDecision) {
  await post(`${pathOf(number)}/decision`, decision);
}

/** Write an entry, which is in use at once. Gives its number. */
export async function writeEntry(projectId: string, entry: NewEntry): Promise<number> {
  const answer = await post(pathOfPoints(projectId), entry);
  return ((await answer.json()) as Point).id;
}

/** Change the words, the kind or the pin of an entry in use. */
export async function changeEntry(number: number, change: EntryChange) {
  await post(pathOf(number), change, "PATCH");
}

/** Keep a point from every agent. */
export async function blockPoint(number: number) {
  await post(`${pathOf(number)}/block`, {});
}

/**
 * Put a point to use that is out of date or was left out. The entries that it speaks
 * against lose their place, unless both hold.
 */
export async function putBack(number: number, bothHold: boolean) {
  await post(`${pathOf(number)}/use-again`, { both_hold: bothHold });
}

/**
 * Say whether one of the `entries` of a point loses its place when a person puts the point
 * to use. That is an entry in use, or an offer on which nobody decided yet.
 */
export function losesPlace({ state }: Pick<Point, "state">): boolean {
  return state === "in_use" || state === "offered";
}

/**
 * Take the newest decision on a point back, with everything that it did. A point that is
 * offered again waits for a person.
 */
export async function undoDecision(number: number) {
  await post(`${pathOf(number)}/undo`, {});
}

/** How far a clearing of the archive goes. The second takes what the first takes too. */
export type Cleared = "unreferenced" | "with_originals";

function pathOfArchive(projectId: string): string {
  return `/api/projects/${encodeURIComponent(projectId)}/memory/archive`;
}

/**
 * What the archive of a memory holds and what each clearing would remove. Null at a server
 * without it, and as long as a page does not ask for it. A new `stand` loads it again.
 */
export function useArchive(projectId: string | null, stand = 0): MemoryArchive | null {
  return useLoaded<MemoryArchive>(
    projectId === null ? null : pathOfArchive(projectId),
    (change) => change.what === "memory" && change.project_id === projectId,
    { stand },
  ).data;
}

/**
 * Remove points from the archive for good. `seen` names those that the page showed. The
 * server refuses it when others would go by now.
 */
export async function clearArchive(projectId: string, what: Cleared, seen: string) {
  await post(`${pathOfArchive(projectId)}/clearing`, { what, seen });
}

/** The steps that are decisions. */
const DECISIONS = new Set<PointStep["what"]>([
  "written",
  "reworded",
  "taken_back",
  "put_to_use",
  "left_out",
  "replaced",
  "out_of_date",
  "blocked",
  "pinned",
  "unpinned",
]);

/**
 * The newest decision on an entry, or null when there is none to take back.
 *
 * One that was taken back is none any more. What the server did follows from the thread,
 * unless it blocked a point that says the same as a blocked one. No undo brings a removed
 * original back, so the decision before that counts.
 */
export function newestDecision({ steps }: Point): PointStep | null {
  const newest = steps.findLast((one) => one.what !== "original_removed");
  if (newest === undefined || !DECISIONS.has(newest.what)) return null;
  return newest.by !== "server" || newest.what === "blocked" ? newest : null;
}

/** Which points of a project a page asks for. */
export interface PointFilter {
  /** A note is taken back, and so is a point of an agent. No entry has that state. */
  state: Exclude<Point["state"], "taken_back">;
  /** Null for every kind. */
  kind: keyof PointPage["by_kind"] | null;
  /** Each of its words stands in the point, in its reason or in what it rests on. */
  text: string;
  /** Those alone that go along with every task, or the others alone. */
  pinned?: boolean;
  /** The id of the thread in which they were found. */
  thread?: string | undefined;
}

/** Say whether a filter looks for words. */
export function isSearch({ text }: PointFilter): boolean {
  return text.trim() !== "";
}

/**
 * The points of a project under a filter, the newest first and at least `most` when there are
 * as many. The server filters, and it counts what each filter would show. Without a filter
 * nothing is asked.
 */
export function usePointPage(
  projectId: string,
  filter: PointFilter | null,
  most: number,
): Loaded<PointPage> {
  const path = filter === null ? null : pathOfPage(projectId, filter, most);
  return usePageAt(projectId, path, { read: readSomePoints });
}

/**
 * What the project did with the points of a thread: its own points that were made from
 * them, in every state and the newest first.
 */
export function useEntriesFrom(projectId: string, threadId: string): Loaded<PointPage> {
  const asked = new URLSearchParams({ thread_id: threadId });
  return usePageAt(projectId, `${pathOfPoints(projectId)}?${asked.toString()}`, {
    read: readEntries,
  });
}

/** How many characters all pinned entries of a project take together, or null at first. */
export function usePinnedCharacters(projectId: string): number | null {
  // The counts come with every page of points, so one point is enough.
  const path = `${pathOfPoints(projectId)}?pinned=true&most=1`;
  return usePageAt(projectId, path).data?.pinned_characters ?? null;
}

/** How many entries of a project are in use, or null at first. The notes are left out. */
export function useCountInUse(projectId: string): number | null {
  const path = `${pathOfPoints(projectId)}?state=in_use&most=1`;
  return usePageAt(projectId, path, { keep: true }).data?.by_state.in_use ?? null;
}

/** What an agent gets as the directory of the memory right now. */
export function useDirectory(projectId: string): Loaded<Directory> {
  return useLoaded<Directory>(
    directoryPath(projectId),
    // The sizes are settings of the project.
    (change) =>
      (change.what === "memory" || change.what === "project") &&
      change.project_id === projectId,
  );
}

function pathOfPage(projectId: string, filter: PointFilter, most: number): string {
  const { state, kind, text, pinned, thread } = filter;
  const asked = new URLSearchParams({ state });
  if (thread !== undefined) asked.set("thread_id", thread);
  if (kind !== null) asked.set("kind", kind);
  if (pinned !== undefined) asked.set("pinned", String(pinned));
  if (isSearch(filter)) asked.set("text", text.trim());
  asked.set("most", String(most));
  return `${pathOfPoints(projectId)}?${asked.toString()}`;
}

function usePageAt(
  projectId: string,
  path: string | null,
  options?: Options<PointPage>,
): Loaded<PointPage> {
  return useLoaded<PointPage>(
    path,
    // An entry also says whether the result of its thread was brought in.
    (change) =>
      (change.what === "memory" || change.what === "thread") &&
      change.project_id === projectId,
    options,
  );
}
