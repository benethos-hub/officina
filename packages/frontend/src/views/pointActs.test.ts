import { expect, test } from "vitest";

import type { Event } from "../api/types";
import { pointActsIn } from "./pointActs";

type Call = [tool: string, given: object | string, answer?: string, fails?: boolean];

/** The events of some calls, each with its answer. */
function eventsOf(...calls: Call[]): Event[] {
  return calls.flatMap(([tool, given, answer = "Done.", fails = false], index) => {
    const text = typeof given === "string" ? given : JSON.stringify(given);
    const both = { call_id: String(index), tool };
    const result = { text: answer, cut: false };
    return [
      {
        position: 2 * index + 1,
        kind: "tool_called",
        data: { ...both, arguments: { text, cut: false } },
      },
      {
        position: 2 * index + 2,
        kind: "tool_returned",
        data: { ...both, succeeded: !fails, result },
      },
    ] as unknown as Event[];
  });
}

/** What was done with which point, in the order of the list. */
function done(...calls: Call[]) {
  return pointActsIn(eventsOf(...calls)).map(({ number, did }) => [number, did]);
}

const FACT = { kind: "fact", text: "It has a gate.", reason: "I saw it." };

test("each decision on a point is found with its reason", () => {
  const acts = pointActsIn(
    eventsOf(
      ["take_in_point", { point: 1, text: "Shorter.", reason: "It holds." }],
      ["leave_points", { points: [2, "3"], reason: "Known." }],
      ["ask_about_point", { point: 4, question: "Is it so?" }],
      ["mark_out_of_date", { point: 5, reason: "It is new." }],
      ["mark_point", FACT, "Point 6 is marked."],
    ),
  );
  const none = { kind: null, text: null };
  expect(acts).toEqual([
    { number: 1, did: "taken_in", kind: null, text: "Shorter.", reason: "It holds." },
    { number: 2, did: "left_out", ...none, reason: "Known." },
    { number: 3, did: "left_out", ...none, reason: "Known." },
    { number: 4, did: "asked", ...none, reason: "Is it so?" },
    { number: 5, did: "out_of_date", ...none, reason: "It is new." },
    { number: 6, did: "marked", ...FACT },
  ]);
});

test("what changed nothing in the memory is left out", () => {
  expect(
    done(
      ["take_in_point", { point: 1 }, "A person decides on point 1.", true],
      ["take_in_point", '{"point": 2, "te'],
      ["take_in_point", { reason: "It names no point." }],
      ["leave_points", { points: [] }, "You named no point, so nothing was left."],
      ["list_points", { level: "offered" }],
      ["mark_point", { ...FACT, kind: "note" }, "Point 3 is marked."],
      ["mark_point", FACT, "An answer of another form."],
    ),
  ).toEqual([]);
  // The call that waits for its answer did nothing yet.
  const [call] = eventsOf(["take_in_point", { point: 1 }]);
  expect(call === undefined ? null : pointActsIn([call])).toEqual([]);
});

test("of several things that were done with one point the last counts", () => {
  expect(
    done(
      ["take_in_point", { point: 1 }],
      ["take_in_point", { point: 2 }],
      ["mark_out_of_date", { point: 1, reason: "It is new." }],
    ),
  ).toEqual([
    [2, "taken_in"],
    [1, "out_of_date"],
  ]);
});

test("a point of its own can be worded anew and taken back", () => {
  const marked: Call = ["mark_point", FACT, "Point 6 is marked."];
  const anew: Call = ["change_point", { point: 6, text: "It has two gates." }];
  expect(pointActsIn(eventsOf(marked, anew))).toEqual([
    { ...FACT, number: 6, did: "marked", text: "It has two gates." },
  ]);
  expect(done(marked, anew, ["take_back_point", { point: 6, reason: "No." }])).toEqual([]);
  // One that it marked as a note is none of these points.
  expect(done(["change_point", { point: 7, text: "A note." }])).toEqual([]);
});
