import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { FakeBeside } from "./fakeBeside";
import { formatBeside } from "./formatBeside";
import { treeOf } from "./markdownTree";

/** What was handed out, each text with its tree. */
let taken: [string, unknown][];

beforeEach(() => {
  vi.useFakeTimers();
  taken = [];
});

afterEach(async () => {
  // What still waits for its turn is over then.
  await vi.advanceTimersByTimeAsync(60_000);
  expect(FakeBeside.all).toEqual([]);
  FakeBeside.does = "answers";
  vi.useRealTimers();
});

function order(text: string) {
  return formatBeside(text, (tree) => taken.push([text, tree]));
}

/** The texts that each worker got, one after the other. */
const atWork = () => FakeBeside.all.map((one) => one.got);

/** Let one of the workers answer. */
async function answer(beside: FakeBeside | undefined, data: unknown) {
  beside?.onmessage({ data });
  await vi.advanceTimersByTimeAsync(0);
}

test("a text gets its tree, and then no worker is left", async () => {
  order("Some *words*");
  order(">".repeat(200));
  await vi.waitFor(() => {
    expect(taken).toHaveLength(2);
  });
  expect(new Map(taken)).toEqual(
    new Map([
      ["Some *words*", treeOf("Some *words*")],
      // No page can show so many quotations in one another.
      [">".repeat(200), null],
    ]),
  );
  expect(FakeBeside.all).toEqual([]);
});

test("four texts are formatted at the same time, and the others wait for their turn", async () => {
  FakeBeside.does = "nothing";
  for (const text of ["1", "2", "3", "4", "5", "6"]) order(text);
  expect(atWork()).toEqual([["1"], ["2"], ["3"], ["4"]]);
  await answer(FakeBeside.all[1], "a tree");
  expect(taken).toEqual([["2", "a tree"]]);
  expect(atWork()).toEqual([["1"], ["2", "5"], ["3"], ["4"]]);
});

test("a text that takes too long gets none, and the next one gets another worker", async () => {
  FakeBeside.does = "nothing";
  for (const text of ["1", "2", "3", "4"]) order(text);
  await vi.advanceTimersByTimeAsync(4_000);
  await answer(FakeBeside.all[0], "a tree");
  for (const text of ["5", "6"]) order(text);
  const ofFive = FakeBeside.all.at(-1);
  await vi.advanceTimersByTimeAsync(1_000);
  expect(taken).toEqual([
    ["1", "a tree"],
    ["2", null],
    ["3", null],
    ["4", null],
  ]);
  // The time of a text begins with the work on it.
  expect(atWork()).toEqual([["5"], ["6"]]);
  expect(FakeBeside.all[0]).toBe(ofFive);
  await vi.advanceTimersByTimeAsync(4_999);
  expect(taken).toHaveLength(5);
});

test("a text gets none when its worker cannot begin", async () => {
  FakeBeside.does = "fails";
  order("1");
  await vi.advanceTimersByTimeAsync(0);
  expect(taken).toEqual([["1", null]]);
});

test("what nobody needs any more is not formatted and not handed out", async () => {
  FakeBeside.does = "nothing";
  const [first, , , , fifth] = ["1", "2", "3", "4", "5", "6"].map(order);
  fifth?.();
  first?.();
  await answer(FakeBeside.all[0], "a tree");
  expect(taken).toEqual([]);
  expect(atWork()).toEqual([["1", "6"], ["2"], ["3"], ["4"]]);
});
