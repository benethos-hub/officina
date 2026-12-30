import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Agent, Event } from "../api/types";
import { App } from "../App";
import { FakeServer, aRun, anAgent, join } from "../live/fakeServer";
import { FakeSocket } from "../live/fakeSocket";

const COMMIT = "0b1c2d3".padEnd(40, "0");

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

/** Open the page of a run in which an engineer spawned two builders. */
async function open(...events: Event[]) {
  window.location.hash = "#/runs/one";
  render(<App />);
  await join();
  const agents = [
    anAgent("a", null, { type: "engineer", branch: "work-a" }),
    anAgent("b", "a", { type: "builder", state: "finished", branch: "work-b" }),
    anAgent("c", "a", { type: "builder", state: "failed", branch: "work-c" }),
  ];
  follow(...agents, ...events);
}

function follow(...sent: (Event | Agent)[]) {
  const socket = FakeSocket.to("/api/live/runs/one?after=0");
  act(() => {
    socket.onopen?.();
    for (const one of sent) {
      socket.send("kind" in one ? one : { kind: "agent_changed", agent: one });
    }
  });
}

function left(position: number, agent: string, branch: string, origin: string | null): Event {
  return {
    position,
    contract: 6,
    id: `event-${String(position)}`,
    run_id: "one",
    agent_id: agent,
    turn: 1,
    seq: position,
    time: "2026-01-02T03:04:05Z",
    kind: "branch_left",
    data: { branch, commit: COMMIT, origin },
  };
}

function notMerged() {
  return screen.queryByRole("region", { name: "Work that is not merged" });
}

test("a run says which work nobody merged, whose it is and where it lies", async () => {
  await open(left(1, "a", "work-c", null));
  const shown = notMerged();
  const entries = within(shown as HTMLElement).getAllByRole("listitem");
  expect(entries.map((one) => one.textContent)).toEqual([
    "failed 3 builderwork-cCommit 0b1c2d3",
  ]);
  expect(shown?.textContent).toMatch(/stays in the repository/);
  expect(
    within(shown as HTMLElement).getByRole("button", { name: "Copy the name of the branch" }),
  ).toBeTruthy();

  // The name leads to the agent.
  fireEvent.click(within(shown as HTMLElement).getByRole("button", { name: /3 builder/ }));
  expect(screen.getByRole("region", { name: "The agent 3 builder" })).toBeTruthy();
});

test("a branch in the copy of an agent above can still be merged", async () => {
  await open(left(1, "b", "work-c", "a"));
  expect(notMerged()).toBeNull();
  expect(screen.getByText(/lies in the working copy of an agent above now/)).toBeTruthy();
  // That one did not merge it either.
  follow(left(2, "a", "work-c", null));
  expect(notMerged()).not.toBeNull();
});

test("a branch that an agent named twice stands there once", async () => {
  await open(
    left(1, "a", "work-b", null),
    left(2, "a", "work-c", null),
    left(3, "a", "work-b", null),
  );
  const entries = within(notMerged() as HTMLElement).getAllByRole("listitem");
  expect(entries.map((one) => one.querySelector(".branch")?.textContent)).toEqual([
    "work-b",
    "work-c",
  ]);
});

test("a run in which all work was merged says nothing on it", async () => {
  await open();
  expect(screen.getByRole("region", { name: "Agents" })).toBeTruthy();
  expect(notMerged()).toBeNull();
});
