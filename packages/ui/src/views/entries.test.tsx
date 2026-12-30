import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Point, PointPage } from "../api/types";
import { App } from "../App";
import { FakeServer, aPointPage, aProject, join, tell } from "../live/fakeServer";
import { anEntry } from "./fakeEntries";

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
  server.gives.set("/api/projects/parking", aProject("parking"));
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

const POINTS = "/api/projects/parking/points";

/** Give a page of the points in one state, and that of the pinned ones among them. */
function give(points: Point[], changes: Partial<PointPage> = {}) {
  const state = points[0]?.state ?? "in_use";
  const pinned = points.filter((one) => one.pinned);
  const pinned_characters = pinned.reduce((sum, one) => sum + (one.characters ?? 0), 0);
  const both = { pinned_characters, ...changes };
  server.gives.set(`${POINTS}?state=${state}`, aPointPage(points, both));
  server.gives.set(`${POINTS}?state=${state}&pinned=true`, aPointPage(pinned, both));
  for (const one of points) {
    server.gives.set(`/api/points/${String(one.id)}`, { ...one, originals: [] });
  }
}

/** The page of the memory with these entries. */
async function open(points: Point[]) {
  give(points);
  window.location.hash = "#/projects/parking/memory";
  render(<App />);
  await join();
}

/** The server did it, and the memory changed with it. */
async function goesOn(points: Point[], changes?: Partial<PointPage>) {
  give(points, changes);
  await tell({ what: "memory", project_id: "parking" });
}

function page() {
  return within(screen.getByRole("main"));
}

/** The words of each entry in a list. */
function wordsIn(name: string) {
  const list = page().queryByRole("list", { name });
  return [...(list?.querySelectorAll("summary .text") ?? [])].map(
    (text) => text.firstChild?.textContent,
  );
}

test("the pinned entries stand first, with what they take of their limit", async () => {
  await open([
    anEntry(9, { characters: 90 }),
    anEntry(7, { pinned: true, characters: 1250 }),
    anEntry(5, { pinned: true, characters: 150 }),
  ]);
  expect(wordsIn("Pinned entries")).toEqual(["point 7", "point 5"]);
  expect(wordsIn("Entries")).toEqual(["point 9"]);
  const meter = page().getByRole("meter", { name: "Used by the pinned entries" });
  expect([meter.ariaValueNow, meter.ariaValueMax]).toEqual(["1400", "4000"]);
  const [first] = page().getAllByText(/characters$/, { selector: ".mark" });
  expect(first?.textContent).toBe(`${(1250).toLocaleString()} characters`);
  // Nothing is asked for that is not there.
  server.asked.length = 0;
  await goesOn([anEntry(9)]);
  expect(server.asked.filter((path) => path.includes("pinned"))).toHaveLength(1);
  server.asked.length = 0;
  await goesOn([anEntry(9), anEntry(8)]);
  expect(server.asked.filter((path) => path.includes("pinned"))).toHaveLength(0);
  expect(page().queryByRole("meter")).toBeNull();
  expect(wordsIn("Entries")).toEqual(["point 9", "point 8"]);
});
