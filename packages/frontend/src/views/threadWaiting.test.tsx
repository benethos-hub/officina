// A command that waits in the run that works in a thread. The page of the thread follows
// that run, as the page of a run does, so the card is there without the waiting lists.

import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Agent, Project, RunOfThread } from "../api/types";
import { App } from "../App";
import {
  FakeServer,
  aProject,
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
