import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Point } from "../api/types";
import { FakeServer, aPoint, aPointPage, aThreadInPage, aThreadPage } from "./fakeServer";
import { readEntries, readPoints, readSomePoints, readSomeThreads } from "./pages";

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

const OF_PROJECT = "/api/projects/parking/points?state=in_use";

/** Points of a project, which come with the newest first. */
function newest(first: number, last: number) {
  return aPointPage(some(last, first).reverse());
}

test("a list is read up to the number in its path, a hundred at a time", async () => {
  server.gives.set(OF_PROJECT, newest(300, 1));
  const first = await readSomePoints(`${OF_PROJECT}&most=20`, never);
  expect(numbers(first?.points)).toEqual(numbers(newest(300, 281).points));
  expect(first?.older).toBe(true);
  // The server gives 20 when nobody names a number.
  expect(server.asked.splice(0)).toEqual([OF_PROJECT]);
  const further = await readSomePoints(`${OF_PROJECT}&most=240`, never);
  expect(numbers(further?.points)).toEqual(numbers(newest(300, 61).points));
  expect(further?.older).toBe(true);
  expect(further?.by_state.in_use).toBe(300);
  expect(server.asked.splice(0)).toEqual([
    `${OF_PROJECT}&most=100`,
    `${OF_PROJECT}&most=100&after=201`,
    `${OF_PROJECT}&most=40&after=101`,
  ]);
  const whole = await readSomePoints(`${OF_PROJECT}&most=320`, never);
  expect(whole?.points).toHaveLength(300);
  expect(whole?.older).toBe(false);
});

test("a new row takes the place of none that was there", async () => {
  const path = `${OF_PROJECT}&most=20`;
  server.gives.set(OF_PROJECT, newest(50, 1));
  const before = await readSomePoints(path, never);
  server.gives.set(OF_PROJECT, newest(53, 1));
  server.asked.splice(0);
  const after = await readSomePoints(path, never, before);
  expect(numbers(after?.points)).toEqual(numbers(newest(53, 31).points));
  expect(server.asked.splice(0)).toEqual([OF_PROJECT, `${OF_PROJECT}&most=3&after=34`]);
  // Without something new it takes one request, for all that is there.
  expect((await readSomePoints(path, never, after))?.points).toHaveLength(23);
  expect(server.asked).toEqual([`${OF_PROJECT}&most=23`]);
});

test("a row that leaves the list brings the next one in its place", async () => {
  const path = `${OF_PROJECT}&most=20`;
  const all = newest(50, 1);
  server.gives.set(OF_PROJECT, all);
  const before = await readSomePoints(path, never);
  server.gives.set(OF_PROJECT, aPointPage(all.points.filter(({ id }) => id !== 45)));
  server.asked.splice(0);
  const after = await readSomePoints(path, never, before);
  expect(after?.points).toHaveLength(20);
  expect(after?.points.at(-1)?.id).toBe(30);
  expect(server.asked).toEqual([OF_PROJECT]);
});

test("threads are read in the same way", async () => {
  const path = "/api/projects/parking/threads/page";
  const threads = Array.from({ length: 130 }, (_, place) => aThreadInPage(`t${String(place)}`));
  server.gives.set(path, aThreadPage(threads));
  const read = await readSomeThreads(`${path}?most=120`, never);
  expect(read?.threads).toEqual(threads.slice(0, 120));
  expect(server.asked).toEqual([`${path}?most=100`, `${path}?after=t99`]);
  expect(await readSomeThreads("/api/projects/trains/threads/page?most=40", never)).toBeNull();
});
