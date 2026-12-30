import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { App } from "../App";
import type { Point, PointStep } from "../api/types";
import {
  FakeServer,
  aPoint,
  aProject,
  aRunOf,
  aThread,
  join,
  settle,
  tell,
} from "../live/fakeServer";

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
  server.gives.set("/api/projects/parking", aProject("parking"));
  server.gives.set("/api/threads/cars", aThread("cars"));
  server.gives.set("/api/threads/cars/runs", [aRunOf("cars", 1, { state: "finished" })]);
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

/** A point that a run left to its thread, made from the point of its first agent. */
function left(id: number, run: number, changes: Partial<Point> = {}): Point {
  const handing: PointStep = {
    decision: `run ${String(run)}`,
    what: "handed_on",
    by: "server",
    agent: null,
    run_id: `run-${String(run)}`,
    reason: "",
    words_before: null,
    time: "2026-01-02T03:04:05Z",
  };
  const engineer = {
    id: `engineer-${String(run)}`,
    type: "engineer",
    run_id: `run-${String(run)}`,
    place: run,
    thread_id: "cars",
    thread: "Cars",
  };
  return aPoint(id, {
    level: "thread",
    thread_id: "cars",
    agent: null,
    found_by: engineer,
    made_from: id - 10,
    steps: [handing],
    ...changes,
  });
}

async function open(points: Point[], address = "#/threads/cars") {
  server.gives.set("/api/threads/cars/points", points);
  window.location.hash = address;
  render(<App />);
  await join();
}

function page() {
  return within(screen.getByRole("main"));
}

function rows(title: string) {
  const found = page().queryByRole("list", { name: title });
  return [...(found?.querySelectorAll<HTMLDetailsElement>("details") ?? [])];
}

/** The facts of a row by their names. */
function factsOf(row: HTMLElement | undefined) {
  const names = [...(row?.querySelectorAll("dt") ?? [])];
  return names.map((name) => [name.textContent, name.nextElementSibling?.textContent]);
}

test("a thread shows what its runs left for the next one, the newest first", async () => {
  await open([
    left(20, 1, {
      text: "The fee is rounded up.",
      reason: "The terms say so.",
      evidence: [{ sort: "file", text: "terms.md" }],
      state: "out_of_date",
      replaced_by: 21,
    }),
    left(21, 3, {
      kind: "decision",
      text: "The fee is rounded down.",
      corrects: 7,
      took_place_of: [20],
    }),
  ]);
  const [newer, older, ...others] = rows("Points for later");
  expect(others).toHaveLength(0);
  expect(newer?.querySelector("summary")?.textContent).toBe(
    "DecisionThe fee is rounded down.engineer, run 3",
  );
  expect(older?.querySelector(".chip")?.textContent).toBe("out of date");
  // What it corrects in the project is known by its number when it cannot be read.
  expect(factsOf(newer)).toEqual([
    ["Marked by", "engineer, run 3"],
    ["Puts right", "point 7"],
    ["Puts right", "The fee is rounded up."],
    ["Number", "21"],
  ]);
  expect(factsOf(older)).toEqual([
    ["Why", "The terms say so."],
    ["Rests on", "the file terms.md"],
    ["Marked by", "engineer, run 1"],
    ["Put right in run 3", "The fee is rounded down."],
    ["Number", "20"],
  ]);
  // The way to the point of the run that it was made from
  expect(older?.querySelector("a")?.getAttribute("href")).toBe("#/runs/run-1/10");
  expect(page().queryByRole("region", { name: "What the checks found" })).toBeNull();
});

test("the findings of a thread stand by themselves, with what became of each", async () => {
  const finding = { kind: "finding", outcome: "open" } as const;
  await open([
    left(20, 1, { ...finding, text: "The README says nothing of it." }),
    left(21, 1, {
      ...finding,
      text: "No test holds the sheet.",
      outcome: "dropped",
      outcome_reason: "It is fixed text.",
    }),
    left(22, 1, { ...finding, text: "It has no title.", state: "out_of_date" }),
  ]);
  expect(rows("Points for later")).toHaveLength(0);
  const found = rows("What the checks found");
  expect(found.map((row) => row.querySelector(".chip")?.textContent)).toEqual([
    "out of date",
    "dropped",
    "open",
  ]);
  const [gone, dropped, stillOpen] = found.map((row) => factsOf(row));
  expect(gone).toEqual([
    ["Found by", "engineer, run 1"],
    ["Number", "22"],
  ]);
  expect(dropped).toContainEqual(["Why it was dropped", "It is fixed text."]);
  expect(stillOpen).toContainEqual(["What became of it", "Nobody has dealt with it yet."]);
});

test("the address of a point opens it on the page of its thread", async () => {
  await open([left(20, 1), left(21, 2)], "#/threads/cars/20");
  const isOpen = () => rows("Points for later").map((row) => row.open);
  expect(isOpen()).toEqual([false, true]);
  expect(document.activeElement).toBe(rows("Points for later")[1]?.querySelector("summary"));
  const loads = server.asked.length;
  await act(async () => {
    window.location.hash = "#/threads/cars/21";
    await new Promise((resolve) => {
      window.addEventListener("hashchange", resolve, { once: true });
    });
  });
  await settle();
  // The page stays, so nothing is loaded again.
  expect(isOpen()).toEqual([true, false]);
  expect(server.asked).toHaveLength(loads);
});

/** That many points of a thread, with the numbers from 1 on. */
function many(count: number, changes: Partial<Point> = {}): Point[] {
  return Array.from({ length: count }, (_, index) => left(index + 1, 1, changes));
}

/** The numbers of the points that stand in a list. */
function numbersIn(title: string) {
  return rows(title).map((row) => Number(factsOf(row).at(-1)?.[1]));
}

test("of many points the newest stand there, and a button shows the older ones", async () => {
  await open(many(9));
  expect(numbersIn("Points for later")).toEqual([9, 8, 7, 6, 5]);
  const button = page().getByRole("button", { name: "Show 4 older ones" });
  button.focus();
  fireEvent.click(button);
  expect(numbersIn("Points for later")).toEqual([9, 8, 7, 6, 5, 4, 3, 2, 1]);
  // The same button takes them away again, so it keeps the focus.
  expect(document.activeElement).toBe(button);
  expect(button.textContent).toBe("Show fewer");
  fireEvent.click(button);
  expect(numbersIn("Points for later")).toEqual([9, 8, 7, 6, 5]);
});

test("a point that stands there stays when new ones come", async () => {
  await open(many(9));
  server.gives.set("/api/threads/cars/points", many(11));
  await tell({ what: "run", thread_id: "cars" });
  expect(numbersIn("Points for later")).toEqual([11, 10, 9, 8, 7, 6, 5]);
  expect(page().getByRole("button", { name: "Show 4 older ones" })).toBeTruthy();
});

test("a single older point stands there itself, not a button for it", async () => {
  await open(many(6));
  expect(numbersIn("Points for later")).toHaveLength(6);
  expect(page().queryByRole("button", { name: /older/ })).toBeNull();
});

test("a link to one of the older points shows them all", async () => {
  await open(many(9), "#/threads/cars/2");
  expect(numbersIn("Points for later")).toHaveLength(9);
  expect(rows("Points for later")[7]?.open).toBe(true);
  expect(page().queryByRole("button", { name: /older|fewer/ })).toBeNull();
});

test("the points wait for what stands above them", async () => {
  server.gives.delete("/api/projects/parking");
  await open([left(20, 1)], "#/threads/cars/20");
  expect(rows("Points for later")).toHaveLength(0);
  server.gives.set("/api/projects/parking", aProject("parking"));
  await tell({ what: "project", project_id: "parking" });
  // The row that the link leads to comes into sight now, and nothing moves it any more.
  const [row] = rows("Points for later");
  expect(document.activeElement).toBe(row?.querySelector("summary"));
});

test("the button says how many of the older findings are open", async () => {
  const settled = many(9, { kind: "finding", outcome: "settled" });
  await open([
    left(1, 1, { kind: "finding", outcome: "open" }),
    // Nobody reads this one any more.
    left(2, 1, { kind: "finding", outcome: "open", state: "out_of_date" }),
    ...settled.slice(2),
  ]);
  expect(numbersIn("What the checks found")).toHaveLength(5);
  expect(page().getByRole("button", { name: "Show 4 older ones, 1 open" })).toBeTruthy();
});

test("a closed thread speaks of no next run", async () => {
  const hint = () => page().getByRole("region", { name: "Points for later" }).querySelector("p");
  await open([left(20, 1)]);
  expect(hint()?.textContent).toContain("The next run of this thread can read them.");
  server.gives.set("/api/threads/cars", aThread("cars", { state: "closed" }));
  await tell({ what: "thread", thread_id: "cars" });
  expect(hint()?.textContent).toMatch(/does not have to find it again\.$/);
});

test("the points of a run come in when it ends", async () => {
  await open([]);
  expect(page().queryByRole("region", { name: "Points for later" })).toBeNull();
  server.gives.set("/api/threads/cars/points", [left(20, 1)]);
  await tell({ what: "run", run_id: "run-1", thread_id: "cars" });
  expect(rows("Points for later")).toHaveLength(1);
});

test("a server that knows no points of a thread shows it as before", async () => {
  await open([]);
  cleanup();
  server.gives.delete("/api/threads/cars/points");
  render(<App />);
  await join();
  expect(page().getByRole("region", { name: "Runs" })).toBeTruthy();
  expect(page().queryByRole("region", { name: /^(Points|What the checks)/ })).toBeNull();
});
