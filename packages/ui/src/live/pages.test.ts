import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Point } from "../api/types";
import { FakeServer, aPoint, aPointPage } from "./fakeServer";
import { readEntries, readPoints } from "./pages";

const OF_RUN = "/api/runs/one/points";
const OF_THREAD = "/api/projects/parking/points?thread_id=fees";

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
});

afterEach(() => {
  vi.unstubAllGlobals();
});

/** The points with the numbers from the first to the last one. */
function some(first: number, last: number): Point[] {
  return Array.from({ length: last - first + 1 }, (_, place) => aPoint(first + place));
}

function numbers(points: Point[] | undefined): number[] | undefined {
  return points?.map(({ id }) => id);
}

const never = new AbortController().signal;

test("a long list is read page by page to its end", async () => {
  server.gives.set(OF_RUN, some(1, 250));
  expect(await readPoints(OF_RUN, never)).toEqual(some(1, 250));
  expect(server.asked).toEqual([
    `${OF_RUN}?most=100`,
    `${OF_RUN}?most=100&after=100`,
    `${OF_RUN}?most=100&after=200`,
  ]);
});

test("a short list takes one request, and a full page one more", async () => {
  server.gives.set(OF_RUN, some(1, 3));
  expect(await readPoints(OF_RUN, never)).toHaveLength(3);
  expect(server.asked).toHaveLength(1);
  server.gives.set(OF_RUN, []);
  expect(await readPoints(OF_RUN, never)).toEqual([]);
  expect(server.asked).toHaveLength(2);
  server.gives.set(OF_RUN, some(1, 100));
  expect(await readPoints(OF_RUN, never)).toHaveLength(100);
  expect(server.asked).toHaveLength(4);
});

test("a server that knows no pages gives the whole list, and the reading ends", async () => {
  const givesAlways = (points: Point[]) => {
    server.gives.set(`${OF_RUN}?most=100`, points);
    server.gives.set(`${OF_RUN}?most=100&after=${String(points.length)}`, points);
  };
  givesAlways(some(1, 150));
  expect(await readPoints(OF_RUN, never)).toEqual(some(1, 150));
  givesAlways(some(1, 100));
  expect(await readPoints(OF_RUN, never)).toEqual(some(1, 100));
  expect(server.asked).toHaveLength(3);
});

test("what the server does not know is no list, also when it goes meanwhile", async () => {
  expect(await readPoints(OF_RUN, never)).toBeNull();
  expect(await readEntries(OF_THREAD, never)).toBeNull();
  server.gives.set(`${OF_RUN}?most=100`, some(1, 100));
  expect(await readPoints(OF_RUN, never)).toBeNull();
  const page = aPointPage(some(1, 1), { older: true });
  server.gives.set(`${OF_THREAD}&most=100`, page);
  expect(await readEntries(OF_THREAD, never)).toBeNull();
});

test("the points of a project are read to the oldest one", async () => {
  const pages: [string, Point[], boolean][] = [
    ["", some(8, 9).reverse(), true],
    ["&after=8", some(5, 7).reverse(), true],
    ["&after=5", some(2, 4).reverse(), false],
  ];
  for (const [behind, points, older] of pages) {
    server.gives.set(`${OF_THREAD}&most=100${behind}`, aPointPage(points, { older }));
  }
  const read = await readEntries(OF_THREAD, never);
  expect(numbers(read?.points)).toEqual([9, 8, 7, 6, 5, 4, 3, 2]);
  expect(read?.older).toBe(false);
  // The server counts all of them with each page.
  expect(read?.by_state).toEqual(aPointPage(some(8, 9)).by_state);
});
