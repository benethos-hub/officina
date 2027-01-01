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

/** A search by text that keeps the spaces of the page. French groups digits with its own. */
const AS_WRITTEN = { normalizer: (text: string) => text };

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
  const taken = new RegExp(`They take 118 of ${most} characters\\.$`);
  expect(part().getByText(taken, AS_WRITTEN)).toBeTruthy();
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

const BY_SUBJECT: NonNullable<Directory["by_subject"]> = {
  text: "- Fees: How a fee is worked out. 3, 5",
  subjects: [
    { name: "Fees", says: "How a fee is worked out.", entries: [3, 5], words: null, found: null },
    { name: "Tests", says: "How to run them.", entries: [], words: "test night", found: 12 },
  ],
  written_at: "2026-01-02T03:04:05Z",
  run_id: "upkeep-4",
  model: "haiku",
  input_tokens: 5_200,
  output_tokens: 640,
};

test("the page shows the subjects when the lines do not fit", async () => {
  give({ by_subject: BY_SUBJECT });
  await open();
  await unfold();
  expect(part().getAllByRole("listitem").map((one) => one.textContent)).toEqual([
    "Fees How a fee is worked out. (entry 3, entry 5)",
    "Tests How to run them. (12 entries, found by “test night”)",
  ]);
  const facts = [...document.querySelectorAll("[aria-label='The directory'] dd")];
  expect(facts[0]?.textContent).toMatch(/ by the model haiku, see its run$/);
  expect(facts[1]?.textContent).toBe(
    `${(5_200).toLocaleString()} tokens in, ${(640).toLocaleString()} out`,
  );
  expect(part().getByRole("link", { name: "see its run" }).getAttribute("href")).toBe(
    "#/runs/upkeep-4",
  );
  // Nothing came since then, and nothing is on its way.
  expect(part().queryByText(/since then|No longer in use|There is no entry/)).toBeNull();
  expect(part().queryByRole("status")).toBeNull();
});

test("the page says what came and what went since the subjects were written", async () => {
  give({
    by_subject: BY_SUBJECT,
    lines: [{ id: 9, kind: "fact", outcome: null, line: "A new one." }],
    left_out: 2,
    out_of_use: [5],
  });
  await open();
  await unfold();
  const lines = part().getByRole("list", { name: "Lines of the directory" });
  expect(lines.textContent).toBe("Fact A new one. (entry 9)");
  expect(part().getByText(/^These entries came or changed since then/)).toBeTruthy();
  expect(part().getByText(/^2 entries do not fit\./)).toBeTruthy();
  expect(part().getByText(/^No longer in use:/).textContent).toContain("entry 5.");

  give({ by_subject: BY_SUBJECT, left_out: 1 });
  await tell({ what: "memory", project_id: "parking" });
  expect(part().getByText(/^1 entry came or changed since then\. No line fits/)).toBeTruthy();
  expect(part().queryByText(/not fit\./)).toBeNull();
});

test("the page says that a directory is written, and that it failed", async () => {
  give({ left_out: 40, being_written: true });
  await open();
  await unfold();
  expect(part().getByRole("status").textContent).toMatch(/^The lines do not fit\. An agent is/);
  give({ by_subject: BY_SUBJECT, being_written: true });
  await tell({ what: "memory", project_id: "parking" });
  expect(part().getByRole("status").textContent).toMatch(/^An agent is writing a new directory/);
  give({ by_subject: BY_SUBJECT, failed_run_id: "upkeep-5" });
  await tell({ what: "memory", project_id: "parking" });
  expect(part().getByRole("status").textContent).toMatch(/failed or was stopped\./);
  expect(part().getByRole("link", { name: "See the run" }).getAttribute("href")).toBe(
    "#/runs/upkeep-5",
  );
});

test("a run for the directory is not named while no agent needs it", async () => {
  const lines = [{ id: 9, kind: "fact", outcome: null, line: "One." }] as const;
  give({ lines: [...lines], being_written: true });
  await open();
  await unfold();
  expect(part().queryByRole("status")).toBeNull();
  give({ most: 0, left_out: 3, failed_run_id: "upkeep-5" });
  await tell({ what: "project", project_id: "parking" });
  expect(part().getByText(/^No line fits into 0 characters/)).toBeTruthy();
  expect(part().queryByRole("status")).toBeNull();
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
