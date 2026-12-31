import { expect, test } from "vitest";

import type { Point, PointStep } from "../api/types";
import { aPoint, anAgent } from "../live/fakeServer";
import { fateOf, knownOf, lastChange, newestOf, sayHanded, storyOf } from "./ofPoints";

const agents = [
  anAgent("top", null, { type: "dispatcher" }),
  anAgent("worker", "top", { type: "engineer" }),
];

function by(id: string) {
  return { id, type: id, run_id: "one", place: 1, thread_id: "fees", thread: "Fees" };
}

function step(what: PointStep["what"], minute: number, changes: Partial<PointStep> = {}) {
  return {
    decision: `${what} at ${String(minute)}`,
    what,
    by: "agent" as const,
    by_user: null,
    agent: by("worker"),
    run_id: "one",
    reason: "",
    words_before: null,
    time: `2026-01-02T03:${String(minute).padStart(2, "0")}:00Z`,
    ...changes,
  };
}

function known(...points: Point[]) {
  return knownOf(points, agents);
}

test("a point says what became of it", () => {
  const entry = aPoint(2, { made_from: 1, agent: by("top") });
  const taken = aPoint(1, { above: "taken_in", taken_in_as: 2 });
  expect(fateOf(aPoint(1), known())).toBeNull();
  expect(fateOf(aPoint(1, { state: "taken_back" }), known())).toBe("taken back");
  expect(fateOf(aPoint(1, { state: "out_of_date" }), known())).toBe("out of date");
  expect(fateOf(aPoint(1, { above: "undecided" }), known())).toBe("not decided");
  expect(fateOf(aPoint(1, { above: "left" }), known())).toBe("left");
  const inThread = aPoint(1, { above: "handed_on", taken_in_as: 7 });
  expect(fateOf(inThread, known(inThread))).toBe("handed on");
  expect(fateOf(taken, known(taken, entry))).toBe("taken in");
  // The agent above took it back again, so it goes no further.
  const gone = aPoint(2, { ...entry, state: "taken_back" });
  expect(fateOf(taken, known(taken, gone))).toBe("left");
});

test("the last change of an entry is of what happened after it came into the memory", () => {
  const changed = (...steps: PointStep[]) => lastChange(aPoint(1, { steps }))?.slice(14, 16);
  const [offered, taken] = [step("offered", 10), step("put_to_use", 12)];
  expect(changed()).toBeUndefined();
  expect(changed(offered, step("asked", 11))).toBeUndefined();
  expect(changed(offered, taken)).toBeUndefined();
  expect(changed(step("handed_on", 10), step("left_out", 12))).toBeUndefined();
  expect(changed(step("written", 10))).toBeUndefined();
  // A clearing of the archive leaves the entry as it is.
  expect(changed(offered, taken, step("original_removed", 13))).toBeUndefined();
  expect(changed(offered, taken, step("pinned", 13))).toBe("13");
  expect(changed(offered, step("left_out", 12), step("put_to_use", 14))).toBe("14");
  expect(changed(step("written", 10), step("reworded", 11), step("undone", 15))).toBe("15");
  // Nobody had decided on this one when its thread took it back.
  expect(changed(offered, step("out_of_date", 11))).toBe("11");
});

test("the outcome of a finding stands at the newest point that was made from it", () => {
  const found = aPoint(1, { kind: "finding", outcome: "open", above: "taken_in", taken_in_as: 2 });
  const open = aPoint(2, { ...found, id: 2, made_from: 1, taken_in_as: 3 });
  const settled = aPoint(3, { kind: "finding", outcome: "settled", made_from: 2 });
  expect(newestOf(found, known(found, open, settled)).id).toBe(3);
  expect(newestOf(found, known(found)).id).toBe(1);
});

test("the story of a point is the same from both of its ends", () => {
  const taken = step("taken_in", 9, { decision: "d", agent: by("top"), reason: "It holds on." });
  const original = aPoint(1, {
    text: "The fee is rounded up to whole euros.",
    agent: by("worker"),
    steps: [
      step("marked", 5),
      step("reworded", 6, { words_before: "The fee is rounded." }),
      { ...taken, reason: "It holds on." },
    ],
  });
  const entry = aPoint(2, {
    text: "Fees are whole euros.",
    made_from: 1,
    agent: by("top"),
    steps: [taken],
  });
  const all = known(original, entry);
  const told = (point: Point) =>
    storyOf(point, all).map(({ step: one, point: { id }, words }) => [one.what, id, words]);
  expect(told(original)).toEqual([
    ["marked", 1, "The fee is rounded."],
    ["reworded", 1, null],
    ["taken_in", 2, "Fees are whole euros."],
  ]);
  expect(told(entry)).toEqual([
    ["marked", 1, "The fee is rounded."],
    ["reworded", 1, "The fee is rounded up to whole euros."],
    ["taken_in", 2, null],
  ]);
});

test("words that were taken in as they were are not said twice", () => {
  const taken = step("taken_in", 9, { agent: by("top") });
  const original = aPoint(1, { text: "Same words.", steps: [step("marked", 5), taken] });
  const entry = aPoint(2, { text: "Same words.", made_from: 1, steps: [taken] });
  const story = storyOf(original, known(original, entry));
  expect(story.map(({ words }) => words)).toEqual([null, null]);
});

test("the story of an entry of the project has the steps that somebody decided", () => {
  const handing = step("handed_on", 7, { by: "server", agent: null });
  const original = aPoint(1, { text: "Whole euros.", steps: [step("marked", 5), handing] });
  const ofThread = aPoint(2, { ...original, id: 2, level: "thread", made_from: 1, steps: [handing] });
  const entry = aPoint(3, {
    ...original,
    id: 3,
    level: "project",
    made_from: 2,
    steps: [
      step("offered", 8, { by: "server", agent: null }),
      step("put_to_use", 9, { by: "coordinator", agent: null }),
    ],
  });
  const all = known(original, ofThread, entry);
  const told = (point: Point) => storyOf(point, all).map((one) => [one.step.what, one.point.id]);
  expect(told(entry)).toEqual([
    ["marked", 1],
    ["put_to_use", 3],
  ]);
  // What went to the thread is noted at both points and told once.
  expect(told(original).filter(([what]) => what === "handed_on")).toEqual([["handed_on", 2]]);
});

test("what a decision did in the project and in the thread is told once", () => {
  const blocked = step("blocked", 9, { by: "person", agent: null });
  const undone = step("undone", 10, { by: "person", agent: null });
  const ofThread = aPoint(2, { level: "thread", steps: [step("marked", 5), blocked, undone] });
  const entry = aPoint(3, {
    level: "project",
    made_from: 2,
    steps: [step("put_to_use", 8, { by: "coordinator", agent: null }), blocked, undone],
  });
  const story = storyOf(entry, known(ofThread, entry));
  expect(story.map((one) => [one.step.what, one.point.id])).toEqual([
    ["marked", 2],
    ["put_to_use", 3],
    ["blocked", 3],
    ["undone", 3],
  ]);
});

test("an agent says what it handed up", () => {
  const [top, worker] = agents as [(typeof agents)[0], (typeof agents)[0]];
  const own = { agent: by("worker"), above: "undecided" as const };
  const points = [
    aPoint(1, own),
    aPoint(2, { ...own, kind: "finding" }),
    aPoint(3, { ...own, kind: "finding" }),
    aPoint(4, { ...own, kind: "note", above: null }),
    aPoint(5, { agent: by("top") }),
  ];
  expect(sayHanded(worker, known(...points))).toBe(
    "It handed 1 point and 2 findings to 1 dispatcher.",
  );
  expect(sayHanded(worker, known(...points.slice(1, 2)))).toBe(
    "It handed 1 finding to 1 dispatcher.",
  );
  expect(sayHanded(worker, known(...points.slice(3)))).toBeNull();
  expect(sayHanded(top, known(...points))).toBeNull();
  const gone = aPoint(6, { agent: by("top"), above: "handed_on" });
  expect(sayHanded(top, known(...points, gone))).toBe("It handed 1 point to the thread.");
  expect(sayHanded(top, knownOf([gone], agents, { inConsole: true }))).toBe("It handed 1 point to the project.");
});
