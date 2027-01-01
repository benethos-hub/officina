import { act, cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { App } from "../App";
import type { Agent, RequestAtWork, RunOfThread } from "../api/types";
import {
  FakeServer,
  aProject,
  aRunOf,
  aThread,
  anAgent,
  join,
} from "../live/fakeServer";
import { FakeSocket } from "../live/fakeSocket";
import { sayAnswer, sayContext } from "./answers";

const RUNNING = aRunOf("cars", 1, { state: "running" });
const RUN = RUNNING.id;

/** A stand-in for what tells the console that the page grew. */
class NoGrowth {
  observe() {
    return undefined;
  }

  disconnect() {
    return undefined;
  }
}

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
  vi.stubGlobal("ResizeObserver", NoGrowth);
  server.gives.set("/api/projects/parking", aProject("parking"));
  server.gives.set(`/api/runs/${RUN}`, RUNNING);
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

async function open(address: string) {
  window.location.hash = address;
  render(<App />);
  await join();
}

async function openThread(run: RunOfThread, kind: "work" | "console" = "work") {
  const thread = aThread("cars", { kind });
  server.gives.set("/api/threads/cars", thread);
  server.gives.set("/api/threads/cars/runs", [run]);
  server.gives.set("/api/projects/parking/threads", [thread]);
  server.gives.set("/api/projects/parking/notes", []);
  server.gives.set("/api/waiting?project=parking", []);
  await open("#/threads/cars");
}

function showAgents(...agents: Agent[]) {
  act(() => {
    const run = FakeSocket.to(`/api/live/runs/${RUN}?after=0`);
    for (const agent of agents) run.send({ kind: "agent_changed", agent });
  });
}

function sign(changes: Partial<RequestAtWork> = {}) {
  act(() => {
    FakeSocket.to("/api/live/changes").send({
      kind: "request_at_work",
      run_id: RUN,
      agent_id: "a",
      phase: "thinks",
      seconds: 80,
      tokens: 18_000,
      ...changes,
    });
  });
}

function progress(name: string): string | null | undefined {
  return screen.queryByRole("note", { name: `Progress of ${name}` })?.textContent;
}

test("each phase has words of its own", () => {
  const tokens = (18_000).toLocaleString();
  const told = { seconds: 80, tokens: 18_000 };
  expect(sayAnswer({ phase: "thinks", ...told })).toBe(
    `The model thinks, 1:20 since the request, about ${tokens} tokens so far.`,
  );
  expect(sayAnswer({ phase: "writes", seconds: 5, tokens: 0 })).toBe(
    "The model writes its answer, 0:05 since the request.",
  );
  expect(sayAnswer({ phase: "calls", ...told })).toContain("the call of a tool");
  expect(sayAnswer({ phase: "waits", seconds: 12, tokens: 0 })).toBe(
    "Waiting for the answer. Nothing has arrived for 0:12.",
  );
});

test("the size of a context that nobody knows is not guessed", () => {
  const used = { context_tokens: 500 };
  const known = sayContext(anAgent("a", null, { ...used, context_window: 2_000 }));
  expect(known).toContain((2_000).toLocaleString());
  const quarter = (0.25).toLocaleString(undefined, { style: "percent" });
  expect(known?.endsWith(`, ${quarter}`)).toBe(true);
  expect(sayContext(anAgent("a", null, { ...used, context_window: null }))).toBe(
    "500 tokens, its size is unknown",
  );
  // The server is older than the page, or no answer has come yet.
  expect(sayContext(anAgent("a", null))).toBeNull();
  expect(sayContext(anAgent("a", null, { context_tokens: null }))).toBeNull();
});

test("the page of a run says how far the answer is", async () => {
  await open(`#/runs/${RUN}`);
  showAgents(anAgent("a", null, { context_tokens: 500, context_window: null }));
  act(() => {
    FakeSocket.to(`/api/live/runs/${RUN}?after=0`).send({
      position: 1,
      contract: 6,
      id: "event",
      run_id: RUN,
      agent_id: "a",
      turn: 1,
      seq: 1,
      time: "2026-01-02T03:04:05Z",
      kind: "model_requested",
      data: { request: 1 },
    });
  });
  const waiting = () => document.querySelector(".waiting")?.textContent;
  expect(waiting()).toBe("Waiting for the answer.");
  sign({ agent_id: "another" });
  expect(waiting()).toBe("Waiting for the answer.");
  sign();
  expect(waiting()).toContain("The model thinks, 1:20");
  sign({ phase: null });
  expect(waiting()).toBe("Waiting for the answer.");
  const card = within(screen.getByRole("region", { name: "The agent 1 reader" }));
  expect(card.getByText("500 tokens, its size is unknown")).toBeTruthy();
});

test("a thread shows the agents at work and keeps the context between requests", async () => {
  await openThread(RUNNING);
  showAgents(
    anAgent("a", null, { state: "waiting" }),
    anAgent("b", "a", { context_tokens: 500, context_window: 1_000 }),
  );
  expect(progress("1 reader")).toBeUndefined();
  expect(progress("2 reader")).toMatch(/^2 readerContext: 500 of/);
  sign({ agent_id: "b" });
  expect(progress("2 reader")).toContain("thinks");
  sign({ agent_id: "b", phase: null });
  expect(progress("2 reader")).toMatch(/^2 readerContext: 500 of/);
});

test("a console shows it, also while the coordinator sums up", async () => {
  await openThread({ ...RUNNING, folds_to: 3 }, "console");
  showAgents(anAgent("a", null));
  sign();
  expect(progress("1 reader")).toContain("thinks");
  // Nobody writes to a coordinator that sums up.
  expect(screen.queryByLabelText(/message/i)).toBeNull();
});

test("the time goes on between two signs, and a lost one goes away", async () => {
  await openThread(RUNNING);
  showAgents(anAgent("a", null));
  vi.useFakeTimers();
  sign();
  act(() => {
    vi.advanceTimersByTime(3_000);
  });
  expect(progress("1 reader")).toContain("1:23");
  sign({ seconds: 84 });
  expect(progress("1 reader")).toContain("1:24");
  // The history around it is read aloud. A clock in it is not.
  expect(
    screen.getByRole("note", { name: "Progress of 1 reader" }).getAttribute("aria-live"),
  ).toBe("off");
  act(() => {
    vi.advanceTimersByTime(31_000);
  });
  expect(progress("1 reader")).toBeUndefined();
  sign({ seconds: 120 });
  expect(progress("1 reader")).toContain("2:00");
  // What a lost connection said last is not known to hold.
  act(() => {
    FakeSocket.to("/api/live/changes").end(1006);
  });
  expect(progress("1 reader")).toBeUndefined();
});
