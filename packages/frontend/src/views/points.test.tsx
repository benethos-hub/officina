import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Agent, Event, Point, PointStep } from "../api/types";
import { App } from "../App";
import {
  FakeServer,
  aPoint,
  aRun,
  aThread,
  anAgent,
  join,
  settle,
  tell,
} from "../live/fakeServer";
import { FakeSocket } from "../live/fakeSocket";

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
  server.gives.set("/api/runs/one", aRun("one", { state: "running" }));
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

const AGENTS = [
  anAgent("top", null, { type: "dispatcher", state: "waiting" }),
  anAgent("worker", "top", { type: "engineer", state: "finished" }),
  anAgent("checker", "worker", { type: "reviewer", state: "finished" }),
];

function by(id: string) {
  const type = AGENTS.find((one) => one.id === id)?.type ?? id;
  return { id, type, run_id: "one", place: 1, thread_id: "fees", thread: "Fees" };
}

function step(what: PointStep["what"], who: string, changes: Partial<PointStep> = {}): PointStep {
  return {
    decision: `${what} by ${who}`,
    what,
    by: "agent",
    by_user: null,
    agent: by(who),
    run_id: "one",
    reason: "",
    words_before: null,
    time: "2026-01-02T03:04:05Z",
    ...changes,
  };
}

/** A point of an agent that marked it itself. */
function marked(id: number, who: string, changes: Partial<Point> = {}): Point {
  const steps = [step("marked", who)];
  return aPoint(id, { agent: by(who), found_by: by(who), steps, ...changes });
}

const TAKEN = step("taken_in", "top", { decision: "taken", reason: "Later runs need it." });
const WARNING = marked(1, "worker", {
  kind: "warning",
  text: "A date turns into a number.",
  reason: "The table looked right in the tests.",
  evidence: [
    { sort: "file", text: "report.py: the first table" },
    { sort: "commit", text: "41c09ab Add the table" },
    { sort: "run", text: "run 1" },
    { sort: "words", text: "I open it as a table" },
  ],
  above: "taken_in",
  taken_in_as: 2,
  steps: [step("marked", "worker"), TAKEN],
});
const ENTRY = aPoint(2, {
  ...WARNING,
  id: 2,
  agent: by("top"),
  text: "Give the column of a date a format.",
  made_from: 1,
  above: null,
  taken_in_as: null,
  steps: [TAKEN],
});

function page() {
  return within(screen.getByRole("main"));
}

async function open(points: Point[], address = "#/runs/one") {
  server.gives.set("/api/runs/one/points", points);
  window.location.hash = address;
  render(<App />);
  await join();
  follow(...AGENTS);
}

/** What the server sends about the run, over the connection of its timeline. */
function follow(...sent: (Event | Agent)[]) {
  const socket = FakeSocket.to("/api/live/runs/one?after=0");
  act(() => {
    socket.onopen?.();
    for (const one of sent) {
      socket.send("kind" in one ? one : { kind: "agent_changed", agent: one });
    }
  });
}

async function pick(name: string) {
  const tree = within(page().getByRole("region", { name: "Agents" }));
  fireEvent.click(tree.getByRole("button", { name }));
  await settle();
}

function rows(title: string) {
  const found = page().queryByRole("list", { name: title });
  return [...(found?.querySelectorAll<HTMLDetailsElement>("details") ?? [])];
}

test("the points of the agent that is picked stand below its card", async () => {
  await open([
    WARNING,
    ENTRY,
    marked(3, "worker", { kind: "note", text: "Still to do:\nthe chart" }),
    marked(4, "worker", { text: "It has 30 files.", above: "undecided" }),
  ]);
  // The first agent waits for the others, and nobody picked one yet.
  await pick("finished 2 engineer");
  const [warning, fact] = rows("Points it marked");
  expect(warning?.querySelector("summary")?.textContent).toBe(
    "WarningA date turns into a number.taken in",
  );
  expect(fact?.querySelector("summary")?.textContent).toBe("FactIt has 30 files.not decided");
  expect(page().getByRole("region", { name: "Points it marked" }).textContent).toContain(
    "When it ended, they went to 1 dispatcher, the agent above it.",
  );
  const [note] = rows("Notes to itself");
  expect(note?.querySelector(".text")?.textContent).toBe("Still to do:");
  expect(note?.querySelector(".quoted")?.textContent).toBe("Still to do:\nthe chart");
  expect(rows("Points it took in")).toHaveLength(0);

  const facts = warning?.querySelector("dl");
  expect(facts?.textContent).toContain("The table looked right in the tests.");
  expect(facts?.textContent).toContain("Number1");
  const pieces = [...(facts?.querySelectorAll(".piece") ?? [])].map((one) => one.textContent);
  expect(pieces).toEqual([
    "the file report.py: the first table",
    "the commit 41c09ab Add the table",
    "run 1",
    '"I open it as a table"',
  ]);
  const names = [...(facts?.querySelectorAll("code") ?? [])].map((one) => one.textContent);
  expect(names).toEqual(["report.py", "41c09ab"]);

  await pick("waits 1 dispatcher");
  expect(rows("Points it marked")).toHaveLength(0);
  expect(rows("Points it took in")).toHaveLength(1);
  // No agent above the first one gets its points.
  expect(page().getByText("From 2 engineer.")).toBeTruthy();
});

test("a way leads from a point that was taken in to its original, and back", async () => {
  await open([WARNING, ENTRY]);
  await pick("waits 1 dispatcher");
  const [entry] = rows("Points it took in");
  const story = within(entry as HTMLElement).getByRole("list", { hidden: true });
  const steps = [...story.querySelectorAll("li")].map((one) => one.textContent);
  expect(steps[0]).toContain("2 engineer marked it, in these words");
  expect(steps[0]).toContain("A date turns into a number.");
  expect(steps[1]).toContain("1 dispatcher took it in");
  expect(steps[1]).toContain("Later runs need it.");
  const [there, ...others] = story.querySelectorAll("a");
  expect(others).toHaveLength(0);
  expect(there?.getAttribute("href")).toBe("#/runs/one/1");

  await go("#/runs/one/1");
  const [original] = rows("Points it marked");
  expect(original?.open).toBe(true);
  expect(document.activeElement).toBe(original?.querySelector("summary"));
  expect(original?.querySelector("a")?.getAttribute("href")).toBe("#/runs/one/2");
  // The page of the run stays, with the connection of its timeline.
  const sockets = FakeSocket.all.filter((one) => one.url.includes("/api/live/runs/one"));
  expect(sockets).toHaveLength(1);

  // To pick the agent that is picked changes nothing.
  await pick("finished 2 engineer");
  expect(window.location.hash).toBe("#/runs/one/1");
  expect(rows("Points it marked")[0]?.open).toBe(true);
  // With another agent the address names no point any more.
  await pick("finished 3 reviewer");
  await vi.waitFor(() => {
    expect(window.location.hash).toBe("#/runs/one");
  });
  expect(page().getByRole("region", { name: "The agent 3 reviewer" })).toBeTruthy();
});

async function go(address: string) {
  await act(async () => {
    window.location.hash = address;
    await new Promise((resolve) => {
      window.addEventListener("hashchange", resolve, { once: true });
    });
  });
  await settle();
}

test("a finding shows its outcome at the agent that made it and at the one that got it", async () => {
  const settling = step("taken_in", "worker", { decision: "settling" });
  const finding = { kind: "finding", outcome: "open" } as const;
  await open([
    marked(5, "checker", {
      ...finding,
      text: "An empty month stops it.",
      above: "taken_in",
      taken_in_as: 8,
      steps: [step("marked", "checker"), settling],
    }),
    marked(6, "checker", { ...finding, text: "The chart has no title.", above: "undecided" }),
    marked(7, "checker", {
      ...finding,
      text: "No test holds the sheet.",
      above: "left",
      steps: [step("marked", "checker"), step("left", "worker", { reason: "It is fixed text." })],
    }),
    aPoint(8, {
      ...finding,
      text: "An empty month stops it.",
      agent: by("worker"),
      found_by: by("checker"),
      made_from: 5,
      outcome: "settled",
      outcome_reason: "It gives zeros now.",
      steps: [settling, step("outcome_set", "worker", { reason: "It gives zeros now." })],
    }),
  ]);
  const marks = (title: string) =>
    rows(title).map((row) => [
      row.querySelector(".text")?.textContent,
      row.querySelector(".chip")?.textContent,
    ]);
  await pick("finished 3 reviewer");
  expect(marks("Findings it made")).toEqual([
    ["An empty month stops it.", "settled"],
    ["The chart has no title.", "open"],
    ["No test holds the sheet.", "left"],
  ]);
  expect(rows("Findings it made")[0]?.textContent).toContain("2 engineer settled it");
  expect(rows("Findings it made")[2]?.textContent).toContain("It is fixed text.");

  await pick("finished 2 engineer");
  expect(marks("Findings it got")).toEqual([
    ["An empty month stops it.", "settled"],
    ["The chart has no title.", "open"],
    ["No test holds the sheet.", "left"],
  ]);
  const [settled, undecided] = rows("Findings it got");
  expect(settled?.querySelector("a")?.getAttribute("href")).toBe("#/runs/one/5");
  expect(undecided?.querySelector("a")?.getAttribute("href")).toBe("#/runs/one/6");
  // Nothing went to the first agent, so nothing is said of it.
  await pick("waits 1 dispatcher");
  expect(page().queryByRole("region", { name: /^Findings/ })).toBeNull();
});

test("the points of the first agent say that they went to the thread", async () => {
  const handing: PointStep = { ...step("handed_on", "top"), by: "server", agent: null };
  const went = { above: "handed_on", taken_in_as: 20 } as const;
  await open([
    marked(1, "top", { text: "It is one file.", ...went, steps: [step("marked", "top"), handing] }),
    marked(2, "top", { kind: "finding", outcome: "open", text: "No test holds it.", ...went }),
  ]);
  await pick("waits 1 dispatcher");
  const [fact] = rows("Points it marked");
  expect(fact?.querySelector(".mark")?.textContent).toBe("handed on");
  expect(fact?.textContent).toContain("The server handed it to the thread");
  expect(within(fact as HTMLElement).getByRole("link", { hidden: true }).getAttribute("href")).toBe(
    "#/threads/fees/20",
  );
  expect(page().getByRole("region", { name: "Points it marked" }).textContent).toContain(
    "When it ended, they went to the thread.",
  );
  // The next run reads an open finding, so it is still open.
  expect(rows("Findings it made")[0]?.querySelector(".chip")?.textContent).toBe("open");
});

test("the points of a run of the console go to the project", async () => {
  const ofConsole = { thread_id: "talk", thread: "Console", project_id: "parking", place: 1 };
  server.gives.set("/api/runs/one", aRun("one", ofConsole));
  server.gives.set("/api/threads/talk", aThread("talk", { kind: "console" }));
  const warning = { kind: "warning", level: "project", text: "Dates break." } as const;
  server.gives.set("/api/points/20", aPoint(20, warning));
  const handing: PointStep = { ...step("handed_on", "top"), by: "server", agent: null };
  const steps = [step("marked", "top"), handing];
  await open([marked(1, "top", { above: "handed_on", taken_in_as: 30, thread_id: "talk", steps })]);
  await pick("waits 1 dispatcher");
  const [fact] = rows("Points it marked");
  expect(fact?.textContent).toContain("The server handed it to the project");
  expect(fact?.querySelector("a")).toBeNull();
  expect(page().getByRole("region", { name: "Points it marked" }).textContent).toContain(
    "When it ended, they went to the project.",
  );
  // What a thread offered is not among the points of the run.
  follow(...called(1, "take_in_point", { point: 20 }));
  await settle();
  const entry = page().getByText("The agent took point 20 into the memory of the project");
  expect(entry.closest("li")?.textContent).toContain("Warning Dates break. (entry 20)");
  expect(page().getByRole("link", { name: "entry 20" }).getAttribute("href")).toBe(
    "#/projects/parking/memory/20",
  );
});

test("a link to a point that was removed from the archive says so", async () => {
  const none = () => page().queryByRole("region", { name: "Point 9" });
  await open([WARNING, ENTRY], "#/runs/one/9");
  follow(...called(1, "take_back_point", { point: 9, reason: "Done." }));
  await settle();
  const act = () =>
    page().getByText("The agent took back point 9").closest("li")?.textContent;
  // A run that goes on loses nothing. The point can be on its way.
  expect(none()).toBeNull();
  expect(act()).not.toContain("removed from the archive");
  server.gives.set("/api/runs/one", aRun("one", { state: "finished" }));
  await tell({ what: "run", run_id: "one" });
  expect(none()?.textContent).toMatch(/It is not here\. A clearing of the archive removes/);
  expect(none()).toBe(document.activeElement);
  expect(act()).toContain("The point was removed from the archive.");
});

test("what a point puts right is said in its own words", async () => {
  server.gives.set("/api/points/9", aPoint(9, { level: "thread", text: "It is one file." }));
  await open([
    marked(1, "worker", { text: "They are 30 files.", corrects: 9 }),
    marked(2, "worker", {
      text: "They are 31 files.",
      state: "taken_back",
      steps: [step("marked", "worker"), step("taken_back", "worker", { reason: "Miscounted." })],
    }),
  ]);
  await pick("finished 2 engineer");
  await settle();
  const [right, wrong] = rows("Points it marked");
  expect(right?.querySelector("dl")?.textContent).toBe(
    "Puts rightIt is one file. (point 9)Number1",
  );
  // That one stands on the page of its thread.
  expect(right?.querySelector("dd a")?.getAttribute("href")).toBe("#/threads/fees/9");
  expect(wrong?.querySelector(".mark")?.textContent).toBe("taken back");
  expect(wrong?.textContent).toContain("2 engineer took it back");
  expect(wrong?.textContent).toContain("Miscounted.");
});

test("a point that an agent marks comes in without a reload", async () => {
  await open([]);
  await pick("finished 3 reviewer");
  expect(page().queryByRole("region", { name: "Points it marked" })).toBeNull();
  server.gives.set("/api/runs/one/points", [marked(1, "checker", { text: "It is one file." })]);
  const frame = { contract: 6 as const, run_id: "one", agent_id: "checker", turn: 1 };
  const time = "2026-01-02T03:04:05Z";
  follow({
    ...frame,
    position: 1,
    id: "event-1",
    seq: 1,
    time,
    kind: "tool_returned",
    by_user: null,
    data: {
      tool: "mark_point",
      call_id: "c",
      succeeded: true,
      result: { text: "Point 1 is marked.", cut: false },
    },
  });
  await settle();
  expect(rows("Points it marked")).toHaveLength(1);
});

function called(position: number, tool: string, given: unknown, succeeded = true): Event[] {
  const frame = {
    contract: 6 as const,
    run_id: "one",
    agent_id: "top",
    turn: 1,
    time: "2026-01-02T03:04:05Z",
  };
  const at = (place: number) => ({ position: place, id: `event-${String(place)}`, seq: place });
  const call = { tool, call_id: `call-${String(position)}` };
  const text = (value: string) => ({ text: value, cut: false });
  return [
    {
      ...frame,
      ...at(position),
      kind: "tool_called",
      data: { ...call, arguments: text(JSON.stringify(given)) },
    },
    {
      ...frame,
      ...at(position + 1),
      kind: "tool_returned",
      by_user: null,
      data: { ...call, succeeded, result: text("what the server said") },
    },
  ];
}

test("the timeline says what an agent did with points, and shows that alone", async () => {
  await open([WARNING, ENTRY]);
  follow(
    ...called(1, "read_file", { path: "report.py" }),
    ...called(3, "take_in_point", { point: 1, text: ENTRY.text, reason: "Later runs need it." }),
    ...called(5, "leave_points", { points: [] }, false),
  );
  const titles = () =>
    [...document.querySelectorAll(".event strong")].map((one) => one.textContent);
  // What did nothing is shown as the call of any other tool, with the reason of the server.
  const ofMemory = ["The agent took in a warning of 2 engineer", "Tool leave_points"];
  expect(titles()).toEqual(["Tool read_file", ...ofMemory]);
  expect(page().getByText("The call failed")).toBeTruthy();
  const kinds = within(page().getByRole("group", { name: "Kind" }));
  fireEvent.click(kinds.getByRole("button", { name: "Points" }));
  expect(titles()).toEqual(ofMemory);
  fireEvent.click(kinds.getByRole("button", { name: "Tools" }));
  expect(titles()).toHaveLength(3);
});

test("the end of an agent says what it handed up", async () => {
  await open([WARNING, ENTRY, marked(4, "worker", { above: "undecided" })]);
  follow({
    contract: 6,
    run_id: "one",
    agent_id: "worker",
    turn: 1,
    position: 1,
    id: "event-1",
    seq: 1,
    time: "2026-01-02T03:04:05Z",
    kind: "agent_finished",
    data: {
      result: { text: "Done.", cut: false },
      outcome: null,
      requests: 2,
      input_tokens: 2400,
      output_tokens: 160,
    },
  });
  expect(page().getByText("It handed 2 points to 1 dispatcher.")).toBeTruthy();
});

test("a server that knows no points shows a run as before", async () => {
  await open([]);
  cleanup();
  server.gives.delete("/api/runs/one/points");
  render(<App />);
  await join();
  follow(...AGENTS);
  await pick("finished 2 engineer");
  expect(page().getByRole("region", { name: "The agent 2 engineer" })).toBeTruthy();
  expect(page().queryByRole("region", { name: /^(Points|Findings|Notes)/ })).toBeNull();
});
