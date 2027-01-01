import { expect, test } from "vitest";

import type { Project, ResultOfThread, Thread } from "../api/types";
import { aProject, aRunOf } from "../live/fakeServer";
import {
  leftWork,
  movesStart,
  onOpening,
  ownRuns,
  wayIn,
  whyNothingMoves,
  wordsOf,
} from "./result";
import { runsSince, takenUpTo } from "./takenBefore";

const STATES = [
  "not_asked",
  "waiting",
  "joining",
  "brought_in",
  "beside",
  "in_use",
  "nothing",
  "failed",
] as const;

const REASONS = [
  "no_agent",
  "not_finished",
  "gave_up",
  "tests_failed",
  "work_missing",
  "refused",
  "unsure",
  "moved_again",
] as const;

type State = ResultOfThread["state"];

function result(state: State, changes: Partial<ResultOfThread> = {}): ResultOfThread {
  const taken = state !== "not_asked";
  return { state, taken, commit: null, start_branch: null, ...changes };
}

/** A closed thread that left work, unless a test says otherwise. */
function ended(what: State | ResultOfThread | null | undefined, changes = {}) {
  const state: Thread["state"] = "closed";
  return {
    state,
    left: true,
    result: typeof what === "string" ? result(what) : what,
    ...changes,
  };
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

test("a run that the server enters is no work of the thread", () => {
  const done = { state: "finished", commit: "1111111aaaa" } as const;
  const own = aRunOf("cars", 1, done);
  const joining = aRunOf("cars", 2, { ...done, purpose: "joining" });
  expect(ownRuns([own, joining])).toEqual([own]);
  expect(leftWork([own])).toBe(true);
  expect(leftWork([joining])).toBe(false);
  // Work counts once its run finished, and with a commit.
  expect(leftWork([aRunOf("cars", 1, { ...done, state: "failed" })])).toBe(false);
  expect(leftWork([aRunOf("cars", 1, { state: "finished" })])).toBe(false);
});

test("each state has its words", () => {
  expect(STATES.map((state) => wordsOf(ended(state), moving)?.short)).toEqual([
    "not taken",
    "being brought in",
    "being brought together",
    "brought in",
    "not brought in",
    "start in use",
    "no work",
    "not brought in",
  ]);
});

test("a result that stayed out says why, without a word of Git", () => {
  const long = (changes: Partial<ResultOfThread>) =>
    wordsOf(ended(result("beside", changes)), moving)?.long;
  const every = REASONS.map((reason) => long({ reason }));
  expect(new Set(every).size).toBe(REASONS.length);
  for (const words of [...every, long({})]) {
    expect(words).toMatch(/^Other work came into the start of the project first\. /);
    expect(words).toMatch(/ The work is kept on the branch of the thread\.$/);
    expect(words).not.toMatch(/conflict|merge|being built/i);
  }
  expect(long({ reason: "tests_failed" })).toContain("After that a test failed.");
  // A server of an earlier version gives no reason.
  expect(long({})).toBe(long({ reason: null }));
  expect(long({})).toContain("This result does not build on it, so it was not brought in.");
});

test("a result that nobody asked for reads by what the project does", () => {
  const words = (project: Project) => wordsOf(ended("not_asked"), project);
  expect(words(moving)?.long).toMatch(/^Nobody took the result/);
  expect(words(still)).toEqual({
    look: "idle",
    short: "on its branch",
    long: "This project moves nothing. The work stays on the branch of the thread.",
  });
  expect(words(remote)?.long).toBe(whyNothingMoves(remote));
  expect(whyNothingMoves(remote)).toMatch(/start at its remote/);
  expect(whyNothingMoves(text)).toBe(
    "This project has no repository, so nothing is moved.",
  );
  // A thread that left nothing has no work that could be kept.
  expect(wordsOf(ended("not_asked", { left: false }), moving)?.short).toBe("no work");
});

test("a thread of before the results were kept says that nothing is known", () => {
  expect(wordsOf(ended(null), moving)?.short).toBe("not known");
  // There is nothing to say about an open thread, without work, or where nothing moves.
  expect(wordsOf(ended(null, { state: "open" }), moving)).toBeNull();
  expect(wordsOf(ended(null, { left: false }), moving)).toBeNull();
  expect(wordsOf(ended(null), still)).toBeNull();
  // A server of an earlier version leaves the result out.
  expect(wordsOf(ended(undefined), moving)).toBeNull();
  expect(wordsOf(ended("not_asked"), text)).toBeNull();
});

/** What was taken of the thread before somebody opened it again. */
const BEFORE = { taken_before: result("brought_in", { counts_to: 3 }) };
const requests = { ...remote, git_server: "forgejo" as const };

test("the runs after an earlier result are those that it does not count for", () => {
  const runs = [2, 3, 4].map((place) => aRunOf("cars", place));
  expect(takenUpTo(BEFORE)).toBe(3);
  expect(runsSince(BEFORE, runs).map((run) => run.place)).toEqual([4]);
  // A thread that was never opened again has none.
  for (const never of [{}, { taken_before: null }]) {
    expect(takenUpTo(never)).toBe(0);
    expect(runsSince(never, runs)).toEqual(runs);
  }
});

test("an open thread says up to which run its result was taken", () => {
  const open = ended(null, { state: "open", ...BEFORE });
  expect(wordsOf(open, moving)).toEqual({
    look: "idle",
    short: "taken up to run 3",
    long: "The thread is open again. What comes after run 3 has to be taken anew.",
  });
  expect(wordsOf(open, text)).toBeNull();
  expect(wayIn(open, moving)).toBeNull();
  expect(wayIn(open, requests)).toBeNull();
});

test.each([
  [moving, "New threads do not start with it. The work is kept"],
  [requests, "It does not go to the Git server. A person can push the branch by hand."],
  [still, "This project moves nothing. The work stays"],
])("a thread that was closed without the work of later runs says so", (project, follows) => {
  const words = wordsOf(ended("not_asked", BEFORE), project);
  expect(words?.short).toBe("not taken after run 3");
  expect(words?.long).toContain(`Nobody took what came after run 3. ${follows}`);
});

test("later runs without work have nothing that somebody could take", () => {
  const nothing = ended("not_asked", { left: false, ...BEFORE });
  expect(wordsOf(nothing, moving)?.long).toBe(
    "After run 3 the thread changed nothing in the repository.",
  );
  expect(wayIn(nothing, moving)).toBeNull();
  // Later work that was brought in reads as any other.
  expect(wordsOf(ended("brought_in", BEFORE), moving)?.short).toBe("brought in");
  expect(wordsOf(ended(result("not_asked", { taken: true }), BEFORE), still)?.short).toBe(
    "on its branch",
  );
});

test("the button that opens a thread again says what happens with its result", () => {
  const stays = (what: State | ResultOfThread | null, project: Project) => {
    const follows = onOpening(ended(what), project);
    expect(follows).toMatch(/^It takes further tasks then\. No run begins by itself\./);
    if (follows.includes("What was taken stays taken.")) return true;
    return follows.includes("The work so far becomes part of its next result.") ? false : null;
  };
  const taken = result("not_asked", { taken: true });
  for (const there of ["brought_in", "nothing"] as const) {
    expect(stays(there, moving)).toBe(true);
  }
  for (const there of ["requested", "pushed"] as const) {
    expect(stays(there, requests)).toBe(true);
  }
  expect(stays(result("not_requested", { reason: "made_before" }), requests)).toBe(true);
  expect(stays(taken, still)).toBe(true);
  // A person left it on its branch, where it could have gone somewhere.
  expect(stays(taken, moving)).toBe(false);
  expect(stays(taken, requests)).toBe(false);
  for (const out of ["not_asked", "beside", "in_use", "failed"] as const) {
    expect(stays(out, moving)).toBe(false);
  }
  expect(stays(result("not_requested", { reason: "no_request" }), requests)).toBe(false);
  // Of an old thread nobody knows it.
  expect(stays(null, moving)).toBeNull();
});

test("a person can bring in whatever the start lacks", () => {
  const button = (what: State | null) => wayIn(ended(what), moving)?.button;
  expect(STATES.filter((state) => button(state) !== undefined)).toEqual([
    "not_asked",
    "beside",
    "in_use",
    "failed",
  ]);
  expect(button("not_asked")).toBe("Take the result");
  expect(button(null)).toBe("Take the result");
  expect(button("beside")).toBe("Ask again");

  // The thread is open again when agents could not bring both together.
  const open = wayIn(ended(result("beside", { reason: "refused" }), { state: "open" }), moving);
  expect(open?.follows).toMatch(/^The thread is open again\./);
  expect(wayIn(ended(result("beside", { reason: "no_agent" })), moving)?.follows).toBe(
    "It helps once the server has such an agent.",
  );
});

test("there is no way in where the server would refuse it", () => {
  for (const what of [...STATES, null, undefined]) {
    expect(wayIn(ended(what), still)).toBeNull();
    expect(wayIn(ended(what), remote)).toBeNull();
    expect(wayIn(ended(what), text)).toBeNull();
    const archived = { ...moving, archived_at: "2026-01-02T03:04:05Z" };
    expect(wayIn(ended(what), archived)).toBeNull();
    expect(wayIn(ended(what, { left: false }), moving)).toBeNull();
  }
  expect(wayIn(ended(null, { state: "open" }), moving)).toBeNull();
});
