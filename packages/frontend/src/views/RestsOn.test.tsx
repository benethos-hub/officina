import { cleanup, render } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import type { Point } from "../api/types";
import { RestsOn } from "./RestsOn";

afterEach(cleanup);

type Sort = Point["evidence"][number]["sort"];

/** What the page says of a piece, and what of it has the look of a name. */
function say(sort: Sort, text: string) {
  const { container } = render(<RestsOn evidence={[{ sort, text }]} />);
  const said = [container.textContent, container.querySelector("code")?.textContent ?? null];
  cleanup();
  return said;
}

test("a piece names the file, the commit or the run", () => {
  expect(say("file", "takings/july.csv")).toEqual(["the file takings/july.csv", "takings/july.csv"]);
  expect(say("file", "report.py: the sum: twice")).toEqual([
    "the file report.py: the sum: twice",
    "report.py",
  ]);
  expect(say("file", "fees.py (two rows: a, b)")).toEqual([
    "the file fees.py (two rows: a, b)",
    "fees.py",
  ]);
  // A name can hold such a sign itself.
  expect(say("file", "report (1).pdf")).toEqual(["the file report (1).pdf", "report (1).pdf"]);
  expect(say("commit", "41c09ab")).toEqual(["the commit 41c09ab", "41c09ab"]);
  expect(say("commit", "41c09ab Add the sum")).toEqual(["the commit 41c09ab Add the sum", "41c09ab"]);
  expect(say("commit", "HEAD")).toEqual(["the commit HEAD", "HEAD"]);
  const id = "6dd9612c-afa4-4feb-8af8-94e4ebb77eec";
  expect([say("run", "2"), say("run", "Run 2: the tests"), say("run", id)]).toEqual([
    ["run 2", null],
    ["run 2: the tests", null],
    [`run ${id}`, null],
  ]);
});

test("the words behind the name of a file have no look of a name", () => {
  for (const [name, words] of [
    ["fees.py:12-14", " adds the fee"],
    ["fees.py:12,15", " and 20-24"],
    ["fees.py:12-14", ", 20-24 (the fee)"],
    ["README.md", " part Tests: 'pytest'"],
    ["docs/fees.md", " row two (whole euros)"],
    ["takings 1.2 src/fees.py:12", " calls it"],
    ["fees July 2026.PDF", " page 2"],
    ["report (1).pdf", " (page 2)"],
    ["the price list", " (a page), row 2"],
    ["https://example.org/fees", " (a list: fees.md, plan.md)"],
    ["fees July 2026.pdf", ""],
    ["LICENSE", ""],
  ] as const) {
    expect(say("file", name + words)).toEqual([`the file ${name}${words}`, name]);
  }
});

test("a sentence stands there as the agent wrote it", () => {
  for (const [sort, text] of [
    ["commit", 'The state is the same: commit 41c09ab "Begin", no files'],
    ["run", "git log: a single commit 41c09ab"],
    ["run", "run_command 'pytest' was refused"],
    ["run", "2 tests failed in the first run"],
    ["run", "12-digit names are refused"],
  ] as const) {
    expect(say(sort, text)).toEqual([text, null]);
  }
  expect(say("words", "please in German")).toEqual(['"please in German"', null]);
});
