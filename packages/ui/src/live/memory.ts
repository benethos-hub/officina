// The memory of a project: the points that its threads offered to it.

import { post } from "../api/post";
import type { Point, PointDecision, PointPage } from "../api/types";
import { useLoaded } from "./loaded";
import type { Loaded } from "./loaded";

/** The most characters of an entry, and of the reason for a decision. */
export const MAX_POINT = 600;
export const MAX_REASON = 400;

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

/**
 * Take the newest decision on a point back, with everything that it did. A point that is
 * offered again waits for a person.
 */
export async function undoDecision(number: number) {
  await post(`${pathOf(number)}/undo`, {});
}

/** Which points of a project a page asks for. */
export interface PointFilter {
  /** An agent alone takes a point back. No point of a project has that state. */
  state: Exclude<Point["state"], "taken_back">;
  /** Null for every kind. */
  kind: keyof PointPage["by_kind"] | null;
  /** Each of its words stands in the point, in its reason or in what it rests on. */
  text: string;
  /** Those alone that go along with every task. */
  pinned?: true;
}

/**
 * One page of the points of a project under a filter, the newest first. The server
 * filters, and it counts what each filter would show. The page begins behind the point
 * `after`.
 */
export function usePointPage(
  projectId: string,
  filter: PointFilter,
  after?: number,
): Loaded<PointPage> {
  return usePageAt(projectId, pathOfPage(projectId, filter, after));
}

/** The first page of the pinned entries under a filter. Nothing is asked without one. */
export function usePinned(projectId: string, filter: PointFilter, some: boolean) {
  const path = pathOfPage(projectId, { ...filter, pinned: true });
  return usePageAt(projectId, some ? path : null).data;
}

function pathOfPage(projectId: string, filter: PointFilter, after?: number): string {
  const { state, kind, text, pinned } = filter;
  const asked = new URLSearchParams({ state });
  if (kind !== null) asked.set("kind", kind);
  if (pinned === true) asked.set("pinned", "true");
  if (text.trim() !== "") asked.set("text", text.trim());
  if (after !== undefined) asked.set("after", String(after));
  return `${pathOfPoints(projectId)}?${asked.toString()}`;
}

function usePageAt(projectId: string, path: string | null): Loaded<PointPage> {
  return useLoaded<PointPage>(
    path,
    // An entry also says whether the result of its thread was brought in.
    (change) =>
      (change.what === "memory" || change.what === "thread") &&
      change.project_id === projectId,
  );
}
