import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Directory } from "../api/directory";
import type { Point } from "../api/types";
import { App } from "../App";
import { FakeServer, aPointPage, aProject, join, settle, tell } from "../live/fakeServer";
import { anEntry } from "./fakeEntries";

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
  server.gives.set(PATH, aProject("parking"));
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

const PATH = "/api/projects/parking";
const DIRECTORY = `${PATH}/memory/directory`;

function give(changes: Partial<Directory>) {
  const none: Directory = {
    lines: [],
    size: 0,
    most: 2_000,
    left_out: 0,
    whole: 0,
    by_subject: null,
    out_of_use: [],
    being_written: false,
    failed_run_id: null,
  };
  server.gives.set(DIRECTORY, { ...none, ...changes });
}

async function open(entries: Point[] = [anEntry(9)]) {
  server.gives.set(`${PATH}/points?state=in_use`, aPointPage(entries));
  window.location.hash = "#/projects/parking/memory";
  render(<App />);
  await join();
}

const SUMMARY = "What an agent gets as the directory";

/** Open the part. What is in it is loaded then. */
async function unfold() {
  const fold = screen.getByText(SUMMARY).closest("details");
  if (fold === null) throw new Error("no part that folds");
  fold.open = true;
  fireEvent(fold, new Event("toggle"));
  await settle();
}

function part() {
  return within(screen.getByRole("region", { name: "The directory" }));
}

test("the page shows the lines as an agent gets them", async () => {
  give({
    lines: [
      {
        id: 9,
        kind: "convention",
        outcome: null,
        line: "Read before you change how a fee is rounded.",
      },
      { id: 7, kind: "finding", outcome: "open", line: "A test for the night is missing." },
      { id: 4, kind: "fact", outcome: null, line: "The rates stand in one file." },
    ],
    size: 118,
  });
  await open();
  expect(server.asked).not.toContain(DIRECTORY);
  await unfold();
  const most = (2_000).toLocaleString();
  expect(part().getByText(new RegExp(`They take 118 of ${most} characters\\.$`))).toBeTruthy();
  const [first, finding, last] = part().getAllByRole("listitem");
  expect(first?.textContent).toMatch(/^Convention.*Read before you change how a fee is rounded\./);
  expect(finding?.textContent).toMatch(/^Finding.*missing\. \(open, entry 7\)$/);
  expect(last?.textContent).toMatch(/^Fact.*The rates stand in one file\./);
  expect(part().getByRole("link", { name: "entry 4" }).getAttribute("href")).toBe(
    "#/projects/parking/memory/4",
  );
  expect(part().queryByText(/not fit|whole/)).toBeNull();
});

test("the lines are loaded again when the memory or a size changes", async () => {
  give({ lines: [{ id: 9, kind: "fact", outcome: null, line: "First." }], size: 20 });
  await open();
  await unfold();
  give({ lines: [{ id: 9, kind: "fact", outcome: null, line: "Second." }], size: 21 });
  await tell({ what: "memory", project_id: "parking" });
  expect(part().getByText(/Second\./)).toBeTruthy();
  give({ most: 10, left_out: 1 });
  await tell({ what: "project", project_id: "parking" });
  expect(part().getByText("No line fits into 10 characters, so an agent gets no directory."))
    .toBeTruthy();
  expect(part().queryByRole("list")).toBeNull();
});

test("the page says what does not stand in the directory", async () => {
  give({ lines: [{ id: 9, kind: "fact", outcome: null, line: "One." }], size: 20, left_out: 3, whole: 1 });
  await open();
  await unfold();
  expect(part().getByText(/^3 entries do not fit\. An agent is told how many there are/)).toBeTruthy();
  expect(part().getByText("1 pinned entry goes along whole, so it has no line here.")).toBeTruthy();
});

test("a server that does not show the directory is named as older", async () => {
  await open();
  await unfold();
  expect(part().getByText("The server is older than this page and does not show it.")).toBeTruthy();
});

test("without an entry and at an older server there is no such part", async () => {
  await open([]);
  expect(screen.queryByText(SUMMARY)).toBeNull();
  cleanup();
  const older = aProject("parking");
  delete older.directory_size;
  server.gives.set(PATH, older);
  await open();
  expect(screen.queryByText(SUMMARY)).toBeNull();
});
