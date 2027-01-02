// What a person begins for one agent goes to no other one, and it is not lost.

import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Agent } from "../api/types";
import { App } from "../App";
import {
  FakeServer,
  aProject,
  aRun,
  aRunOf,
  aThread,
  anAgent,
  join,
  settle,
  tell,
} from "../live/fakeServer";
import { FakeSocket } from "../live/fakeSocket";

const TEXT = "Stop. Use the other table.";
const AT_WORK = { state: "working", compaction_wish: null } as const;
const WAITS = { state: "waiting", compaction_wish: null } as const;

const architect = (changes: Partial<Agent>) =>
  anAgent("a", null, { type: "architect", ...changes });
const builder = (changes: Partial<Agent>) => anAgent("b", "a", { type: "builder", ...changes });

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
  // The acts of a run are those of its project, so the server gives it.
  server.gives.set("/api/projects/parking", aProject("parking"));
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

/** A run in which the builder works and the architect waits for it. */
async function openRun() {
  server.gives.set("/api/runs/one", aRun("one", { state: "running" }));
  window.location.hash = "#/runs/one";
  render(<App />);
  await join();
  change("one", architect(WAITS), builder(AT_WORK));
}

/** The same in the newest run of a thread. */
async function openThread() {
  server.gives.set("/api/projects/parking", aProject("parking"));
  server.gives.set("/api/threads/cars", aThread("cars"));
  server.gives.set("/api/threads/cars/runs", [aRunOf("cars", 1, { state: "running" })]);
  window.location.hash = "#/threads/cars";
  render(<App />);
  await join();
  change("cars-1", architect(WAITS), builder(AT_WORK));
}

/** The run of the thread ends together with its agents. */
async function endThread() {
  change("cars-1", builder({ state: "finished" }), architect({ state: "finished" }));
  const ended = aRunOf("cars", 1, { state: "finished", answer: "Nine cars." });
  server.gives.set("/api/threads/cars/runs", [ended]);
  await tell({ what: "run", run_id: "cars-1", thread_id: "cars" });
  expect(page().getByText("Nine cars.")).toBeTruthy();
}

function change(run: string, ...agents: Agent[]) {
  const socket = FakeSocket.to(`/api/live/runs/${run}?after=0`);
  act(() => {
    for (const agent of agents) socket.send({ kind: "agent_changed", agent });
  });
}

function page() {
  return within(screen.getByRole("main"));
}

function fieldFor(name: string) {
  return page().getByRole<HTMLTextAreaElement>("textbox", { name: `Message to ${name}` });
}

function write(name: string, text = TEXT) {
  fireEvent.change(fieldFor(name), { target: { value: text } });
}

/** The button of the field in which the text stands. */
function send(name: string) {
  const form = fieldFor(name).closest("form") as HTMLElement;
  return within(form).getByRole<HTMLButtonElement>("button", { name: "Send" });
}

/** The button that makes the text the next task. */
function asNextTask() {
  return page().queryByRole("button", { name: "Use it as the next task" });
}

async function press(button: HTMLElement) {
  fireEvent.click(button);
  await settle();
}

const toAgent = (id: string) => ({
  method: "POST",
  path: `/api/agents/${id}/messages`,
  body: { text: TEXT },
});

test("a text on the page of a run waits when its agent ends, and goes to no other one", async () => {
  await openRun();
  write("2 builder");
  change("one", builder({ state: "finished" }), architect(AT_WORK));
  expect(fieldFor("2 builder").value).toBe(TEXT);
  expect(page().getByText(/^The agent 2 builder is at its end\. It takes no message\./)).toBeTruthy();
  expect(send("2 builder").disabled).toBe(true);
  fireEvent.keyDown(fieldFor("2 builder"), { key: "Enter" });
  await settle();
  expect(server.sent).toEqual([]);
  // A person can give it to another one.
  await press(page().getByRole("button", { name: "works 1 architect" }));
  expect(page().queryByText(/is at its end/)).toBeNull();
  await press(send("1 architect"));
  expect(server.sent).toEqual([toAgent("a")]);
});

test("a text on the page of a run goes to its agent while that one waits for others", async () => {
  await openRun();
  write("2 builder");
  change("one", builder(WAITS), anAgent("c", "b"));
  await press(send("2 builder"));
  expect(server.sent).toEqual([toAgent("b")]);
});

test("a field that is empty again says that its agent takes no message", async () => {
  await openRun();
  write("2 builder");
  change("one", builder({ state: "finished" }), architect({ state: "finished" }));
  // Nobody is left who could take the text.
  const said = "The agent 2 builder is at its end. It takes no message.";
  expect(page().getByText(said).getAttribute("role")).toBe("status");
  write("2 builder", "");
  expect(page().queryByRole("textbox", { name: /Message to/ })).toBeNull();
  expect(page().getByText(said).className).toBe("nofield");
});

test("the wish for a compaction stays with the agent for which it was begun", async () => {
  await openRun();
  await press(page().getByRole("button", { name: "Compact the history of 2 builder now" }));
  const form = () => within(page().getByRole("form", { name: "Compact the history of 2 builder" }));
  const words = { target: { value: "Keep the prices." } };
  fireEvent.change(form().getByLabelText("What to keep"), words);
  change("one", builder(WAITS), anAgent("c", "b", AT_WORK));
  await press(form().getByRole("button", { name: "Compact" }));
  expect(server.sent).toEqual([
    { method: "POST", path: "/api/agents/b/compaction", body: { keep: "Keep the prices." } },
  ]);
});

test("the form for a compaction goes away with its agent", async () => {
  await openRun();
  await press(page().getByRole("button", { name: "Compact the history of 2 builder now" }));
  change("one", builder({ ...AT_WORK, state: "finished" }), architect(AT_WORK));
  expect(page().getByRole("region", { name: "The agent 2 builder" })).toBeTruthy();
  expect(page().queryByRole("form", { name: /Compact the history/ })).toBeNull();
});

test("a text at the run of a thread waits when its agent ends, until a person picks another", async () => {
  await openThread();
  expect(page().queryByLabelText("Agent")).toBeNull();
  write("2 builder");
  change("cars-1", builder({ state: "finished" }), architect(AT_WORK));
  expect(fieldFor("2 builder").value).toBe(TEXT);
  expect(page().getByText(/^The agent 2 builder is at its end\. It takes no message\./)).toBeTruthy();
  fireEvent.keyDown(fieldFor("2 builder"), { key: "Enter" });
  await settle();
  expect(server.sent).toEqual([]);
  // The run goes on, so the text is no next task yet.
  expect(asNextTask()).toBeNull();
  const agents = page().getByLabelText<HTMLSelectElement>("Agent");
  expect([...agents.options].map((one) => one.text)).toEqual(["2 builder", "1 architect"]);
  expect(agents.value).toBe("b");
  fireEvent.change(agents, { target: { value: "a" } });
  expect(page().queryByLabelText("Agent")).toBeNull();
  await press(send("1 architect"));
  expect(server.sent).toEqual([toAgent("a")]);
});

test("a text at the run of a thread goes to its agent while that one waits for others", async () => {
  await openThread();
  write("2 builder");
  change("cars-1", builder(WAITS), anAgent("c", "b"));
  expect(page().getByLabelText<HTMLSelectElement>("Agent").value).toBe("b");
  await press(send("2 builder"));
  expect(server.sent).toEqual([toAgent("b")]);
  // The field is empty and belongs to the one at work again.
  expect(fieldFor("3 reader").value).toBe("");
});

test("a text at the run of a thread stays when the run ends, until the field is empty", async () => {
  await openThread();
  write("2 builder");
  await endThread();
  expect(fieldFor("2 builder").value).toBe(TEXT);
  const said = "The agent 2 builder is at its end. It takes no message.";
  expect(page().getByText(said).getAttribute("role")).toBe("status");
  expect(send("2 builder").disabled).toBe(true);
  write("2 builder", "");
  expect(page().queryByRole("textbox", { name: /Message to/ })).toBeNull();
  expect(page().queryByText(said)).toBeNull();
});

test("a field at the run of a thread in which nothing stands goes away with the run", async () => {
  await openThread();
  write("2 builder");
  write("2 builder", "");
  await endThread();
  expect(page().queryByRole("textbox", { name: /Message to/ })).toBeNull();
});

test.each([
  ["becomes the next task", "", TEXT],
  ["goes below the next task that a person began", "Sort it too.", `Sort it too.\n\n${TEXT}`],
])("a text that stayed at an ended run %s", async (_, begun, after) => {
  await openThread();
  write("2 builder");
  const next = page().getByLabelText<HTMLTextAreaElement>("The next task");
  fireEvent.change(next, { target: { value: begun } });
  await endThread();
  await press(asNextTask() as HTMLElement);
  expect(next.value).toBe(after);
  expect(page().queryByRole("textbox", { name: /Message to/ })).toBeNull();
  expect(server.sent).toEqual([]);
});

test("a closed thread offers no next task for a text that stayed", async () => {
  await openThread();
  write("2 builder");
  server.gives.set("/api/threads/cars", aThread("cars", { state: "closed" }));
  await tell({ what: "thread", thread_id: "cars" });
  await endThread();
  expect(page().getByText(/^The thread is closed\./)).toBeTruthy();
  expect(fieldFor("2 builder").value).toBe(TEXT);
  expect(asNextTask()).toBeNull();
});
