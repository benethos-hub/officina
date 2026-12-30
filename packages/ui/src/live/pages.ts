// Lists of points that the server gives in pages. A page of the interface needs them whole.

import type { Point, PointPage } from "../api/types";
import { read } from "./loaded";

/** The most points that the server gives at once. */
const MOST = 100;

/**
 * Read the points of a run or of a thread to their end, the oldest first. Null when the
 * server does not know the run or the thread.
 */
export async function readPoints(
  path: string,
  signal: AbortSignal,
): Promise<Point[] | null> {
  const all: Point[] = [];
  let last = 0;
  for (;;) {
    const behind = last === 0 ? "" : `&after=${String(last)}`;
    const page = await read<Point[]>(`${path}?most=${String(MOST)}${behind}`, signal);
    if (page === null) return null;
    const further = page.filter(({ id }) => id > last);
    all.push(...further);
    last = all.at(-1)?.id ?? 0;
    // A server of an earlier version knows no pages. It gives the whole list each time.
    if (page.length !== MOST || further.length === 0) return all;
  }
}

/**
 * Read the points of a project under a filter to their end, the newest first. The path
 * holds the filter. The counts are those of the first page.
 */
export async function readEntries(
  path: string,
  signal: AbortSignal,
): Promise<PointPage | null> {
  const first = await read<PointPage>(`${path}&most=${String(MOST)}`, signal);
  if (first === null) return null;
  const all = [...first.points];
  let more = first.older;
  while (more) {
    const last = String(all.at(-1)?.id);
    const page = await read<PointPage>(
      `${path}&most=${String(MOST)}&after=${last}`,
      signal,
    );
    if (page === null) return null;
    all.push(...page.points);
    more = page.older && page.points.length > 0;
  }
  return { ...first, points: all, older: false };
}
