// What waits in the run that works in a thread. The page of the thread follows that run,
// as the page of a run does, so the cards are there without the waiting lists.

import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Agent, Project, RunOfThread } from "../api/types";
import { App } from "../App";
import {
  FakeServer,
  aProject,
  aQuestion,
  aRunOf,
  aThread,
  anAgent,
  join,
  settle,
  tell,
} from "../live/fakeServer";
import { FakeSocket } from "../live/fakeSocket";

const COMMAND = { step: 2, call_id: "call", command: "rm -r build", reason: "It removes." };
const ASKS = "May the agent 1 reader run this command?";

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
  server.gives.set("/api/threads/cars", aThread("cars"));
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

const working = () => aRunOf("cars", 1, { state: "running" });

async function open(runs: RunOfThread[] = [working()], changes: Partial<Project> = {}) {
  server.gives.set("/api/projects/parking", aProject("parking", changes));
  server.gives.set("/api/threads/cars/runs", runs);
  window.location.hash = "#/threads/cars";
  const shown = render(<App />);
  await join();
  return shown;
}

function send(...agents: Agent[]) {
  const socket = FakeSocket.ofRun("cars-1");
  act(() => {
    socket.onopen?.();
    for (const agent of agents) socket.send({ kind: "agent_changed", agent });
  });
}

const waits = () => anAgent("a", null, { state: "waiting", commands: [COMMAND] });

function page() {
  return within(screen.getByRole("main"));
}

test("a command of the run that works waits on the page of the thread", async () => {
  await open();
  send(waits());
  const card = within(page().getByRole("article", { name: "A command of 1 reader" }));
  expect(card.getByRole("heading", { name: ASKS })).toBeTruthy();
  expect(card.getByRole("link", { name: "Run 1" }).getAttribute("href")).toBe("#/runs/cars-1");
  // The thread says so at its head, as the list of the threads does.
  expect(page().getAllByText("asks").length).toBeGreaterThan(0);
  fireEvent.click(card.getByRole("button", { name: "Allow" }));
  await settle();
  expect(server.sent).toEqual([
    {
      method: "POST",
      path: "/api/agents/a/verdict",
      body: { step: 2, call_id: "call", verdict: "allow" },
    },
  ]);
});

test.each(["read", "write"] as const)(
  "who has %s access sees the command and who decides on it, without a button",
  async (access) => {
    await open([working()], { access });
    send(waits());
    const card = within(page().getByRole("article", { name: "A command of 1 reader" }));
    expect(card.getByText("Only Ada decides on this command.")).toBeTruthy();
    expect(card.queryByRole("button")).toBeNull();
    // Nothing there is for the one who reads the page.
    expect(page().getByRole("region", { name: "Waiting" })).toBeTruthy();
    expect(page().queryByRole("region", { name: "Waiting for you" })).toBeNull();
  },
);

test("the page follows the run only while it works, and asks for its agents alone", async () => {
  await open();
  const socket = FakeSocket.ofRun("cars-1");
  expect(socket.url).toMatch(/\/api\/live\/runs\/cars-1\?after=9007199254740991$/);
  const runs = () => FakeSocket.all.filter((one) => one.url.includes("/api/live/runs/"));
  // One connection to the run, beside the one to the changes of the lists.
  expect(runs()).toHaveLength(1);
  send(waits());
  expect(socket.closed).toBe(false);

  server.gives.set("/api/threads/cars/runs", [aRunOf("cars", 1, { state: "finished" })]);
  await tell({ what: "run", run_id: "cars-1", thread_id: "cars" });
  expect(socket.closed).toBe(true);
  expect(page().queryByRole("article", { name: "A command of 1 reader" })).toBeNull();
  expect(runs()).toHaveLength(1);
});

test("the connection to the run ends when the page closes", async () => {
  const shown = await open();
  const socket = FakeSocket.ofRun("cars-1");
  expect(socket.closed).toBe(false);
  shown.unmount();
  expect(socket.closed).toBe(true);
});

test("the run that works is followed also behind a long line", async () => {
  const line = Array.from({ length: 25 }, (_, at) =>
    aRunOf("cars", at + 2, { state: "waiting", began: false }),
  );
  await open([working(), ...line]);
  send(waits());
  expect(page().getByRole("heading", { name: ASKS })).toBeTruthy();
});

const asks = () => anAgent("a", null, { state: "waiting", question: "Which one?" });
const paused = (pause_reason: "money" | "provider_away") =>
  anAgent("a", null, {
    state: "paused",
    pause_reason,
    paused_since: "2026-01-02T03:04:05Z",
  });

test("one who reads sees the question of the run, without a field for the answer", async () => {
  await open([working()], { access: "read" });
  send(asks());
  const card = within(page().getByRole("article", { name: "A question of 1 reader" }));
  expect(card.getByRole("heading", { name: "The agent 1 reader asks" })).toBeTruthy();
  expect(card.getByText("Which one?")).toBeTruthy();
  expect(card.getByRole("link", { name: "Run 1" })).toBeTruthy();
  expect(card.queryByRole("textbox")).toBeNull();
  expect(page().getByRole("region", { name: "Waiting" })).toBeTruthy();
  expect(page().getAllByText("asks").length).toBeGreaterThan(0);
});

test("one who reads sees a pause that waits for a person, without a way to end it", async () => {
  await open([working()], { access: "read" });
  send(paused("money"));
  const card = within(page().getByRole("article", { name: "The pause of 1 reader" }));
  expect(card.getByRole("heading", { name: "The money for the model is used up." })).toBeTruthy();
  expect(card.queryByRole("button")).toBeNull();
  expect(page().getByRole("region", { name: "Waiting" })).toBeTruthy();
});

test("a pause that ends by itself waits for nobody", async () => {
  await open([working()], { access: "read" });
  send(paused("provider_away"));
  expect(page().queryByRole("region", { name: "Waiting" })).toBeNull();
});

test("who may answer gets the question from the list, and only once", async () => {
  server.gives.set("/api/waiting", [
    aQuestion("cars-1", { agent_id: "a", agent: "1 reader", thread_id: "cars" }),
  ]);
  await open([working()], { access: "write" });
  send(asks());
  const card = within(page().getByRole("article", { name: "A question of 1 reader" }));
  expect(card.getByRole("heading", { name: "The agent 1 reader asks you" })).toBeTruthy();
  expect(card.getByRole("textbox", { name: "Answer" })).toBeTruthy();
});

const listed = (call_id: string) =>
  aQuestion("cars-1", {
    agent_id: "a",
    thread_id: "cars",
    question: null,
    command: { ...COMMAND, call_id },
  });

test("the card says since when a command waits, as the list of what waits has it", async () => {
  server.gives.set("/api/waiting", [listed("call")]);
  await open();
  send(waits());
  const card = page().getByRole("article", { name: "A command of 1 reader" });
  expect(card.textContent).toContain("1 reader asks, since");
});

test("a card whose command the list does not hold says no time", async () => {
  server.gives.set("/api/waiting", [listed("another")]);
  await open();
  send(waits());
  const card = page().getByRole("article", { name: "A command of 1 reader" });
  expect(card.textContent).not.toContain("since");
});

