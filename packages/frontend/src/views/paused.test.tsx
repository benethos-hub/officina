// An agent whose model gives no answer for long is paused. The server lets it go on later.

import { act, cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Agent, Event } from "../api/types";
import { App } from "../App";
import { FakeServer, aPausedAgent, aRun, anAgent, join } from "../live/fakeServer";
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

/** Open the page of the run with what the server sends about it. */
async function open(...sent: (Event | Agent)[]) {
  window.location.hash = "#/runs/one";
  render(<App />);
  await join();
  follow(...sent);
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

function page() {
  return within(screen.getByRole("main"));
}

test("a paused agent has a mark of its own, which is no failure and asks nobody", async () => {
  await open(anAgent("a", null, { state: "waiting" }), aPausedAgent("b", "a"));
  const tree = within(page().getByRole("region", { name: "Agents" }));
  expect(tree.getByText("paused").className).toBe("chip pause");
  // The agent above waits for it as before, and the run goes on.
  expect(tree.getByText("waits").className).toBe("chip idle");
  expect(page().getByRole("banner").querySelector(".chip")?.textContent).toBe("running");
  expect(page().queryByRole("region", { name: "Waiting for you" })).toBeNull();
});
