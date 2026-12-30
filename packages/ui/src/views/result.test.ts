import { expect, test } from "vitest";

import type { ResultOfThread } from "../api/types";
import { aProject } from "../live/fakeServer";
import { canAskAgain, isLeftOut, movesStart, whyNothingMoves, wordsOf } from "./result";

const STATES = [
  "not_asked",
  "waiting",
  "brought_in",
  "beside",
  "in_use",
  "nothing",
  "failed",
] as const;

function result(state: ResultOfThread["state"]): ResultOfThread {
  return { state, commit: null, start_branch: null };
}

const moving = aProject("parking", { repository: "Parking", moves_start: true });
const still = aProject("parking", { repository: "Parking" });
const remote = aProject("parking", {
  repository: "Parking",
  moves_start: true,
  remote: "https://git.example.org/one/parking.git",
});
const text = aProject("parking");

test("a project moves its start with a repository, the setting and no remote", () => {
  expect(movesStart(moving)).toBe(true);
  expect(movesStart(still)).toBe(false);
  expect(movesStart(remote)).toBe(false);
  expect(movesStart(text)).toBe(false);
  // A server of an earlier version says nothing, and nothing moves there.
  const older = aProject("parking", { repository: "Parking" });
  delete older.moves_start;
  expect(movesStart(older)).toBe(false);
});

test("each state has its words, and none of them names a conflict", () => {
  const short = STATES.map((state) => wordsOf(result(state), moving).short);
  expect(short).toEqual([
    "not taken",
    "being brought in",
    "brought in",
    "beside the start",
    "start in use",
    "no work",
    "not brought in",
  ]);
  for (const state of STATES) {
    expect(wordsOf(result(state), moving).long).not.toMatch(/conflict/i);
  }
  expect(wordsOf(result("beside"), moving).long).toMatch(/is being built\.$/);
});

test("a result that nobody asked for reads by what the project does", () => {
  expect(wordsOf(result("not_asked"), moving).long).toMatch(/^Nobody took the result/);
  expect(wordsOf(result("not_asked"), still)).toEqual({
    look: "idle",
    short: "on its branch",
    long: "This project moves nothing. The work stays on the branch of the thread.",
  });
  expect(wordsOf(result("not_asked"), remote).long).toBe(whyNothingMoves(remote));
  expect(whyNothingMoves(remote)).toMatch(/start at its remote/);
  expect(whyNothingMoves(text)).toBe(
    "This project has no repository, so nothing is moved.",
  );
});

test("a person can ask again after a folder in use and after a failure", () => {
  expect(STATES.filter((state) => canAskAgain(result(state)))).toEqual([
    "in_use",
    "failed",
  ]);
});

test("the start lacks what stayed beside it, and what nobody took where it moves", () => {
  const leftOut = (project: typeof moving) =>
    STATES.filter((state) => isLeftOut(result(state), project));
  expect(leftOut(moving)).toEqual(["not_asked", "beside", "in_use", "failed"]);
  expect(leftOut(still)).toEqual(["beside", "in_use", "failed"]);
  // A thread without a word on its result says nothing.
  expect(isLeftOut(null, moving)).toBe(false);
  expect(isLeftOut(undefined, moving)).toBe(false);
});
