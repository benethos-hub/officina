import { act, cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Agent, Event } from "../api/types";
import { App } from "../App";
import { FakeServer, aRun, anAgent, join } from "../live/fakeServer";
import { FakeSocket } from "../live/fakeSocket";

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

async function open() {
  window.location.hash = "#/runs/one";
  render(<App />);
  await join();
}

function page() {
  return within(screen.getByRole("main"));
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

function started(task: string): Event {
  return {
    position: 1,
    contract: 6,
    id: "event-1",
    run_id: "one",
    agent_id: "a",
    turn: 1,
    seq: 1,
    time: "2026-01-02T03:04:05Z",
    kind: "agent_started",
    data: {
      agent: "reader",
      model: "default",
      task: { text: task, cut: false },
      record: null,
    },
  };
}

test("a run in line shows its task until the timeline holds it", async () => {
  const run = aRun("one", {
    state: "waiting",
    thread_id: "t",
    place: 3,
    thread: "Count cars",
    project_id: "p",
    project: "parking",
  });
  server.gives.set("/api/runs/one", run);
  await open();
  expect(page().getByRole("heading", { level: 1 }).textContent).toBe("Run 3");
  expect(page().getByText(/It waits in line/).textContent).toContain(
    "Entered by a person",
  );
  expect(document.title).toContain("Run 3 of Count cars");
  const task = page().getByText("task one");
  expect(task.className).toBe("said mine");
  expect(page().getByText(/stands here until the run begins/)).toBeTruthy();
  // There is nothing to filter and nobody to write to.
  expect(page().queryByRole("group", { name: "Kind" })).toBeNull();
  expect(page().queryByLabelText(/Message to/)).toBeNull();

  follow(anAgent("a", null), started("task one"));
  // The task stands on the page once.
  const shown = page().getAllByText("task one");
  expect(shown).toHaveLength(1);
  expect(shown[0]?.closest(".event")).not.toBeNull();
  expect(page().queryByText(/stands here until the run begins/)).toBeNull();
  expect(page().getByRole("group", { name: "Kind" })).toBeTruthy();
});

test("what waits in a run stands above the field, and the head says that it asks", async () => {
  server.gives.set("/api/runs/one", aRun("one", { state: "running" }));
  await open();
  const path = page().getByRole("navigation", { name: "Path" });
  expect(path.textContent).toBe("Overview / Runs / Run");
  expect(page().getByRole("banner").querySelector(".chip")?.textContent).toBe("running");
  follow(anAgent("a", null, { state: "waiting", question: "Which rate?" }));
  expect(page().getByRole("banner").querySelector(".chip")?.textContent).toBe("asks");
  const waiting = within(page().getByRole("region", { name: "Waiting for you" }));
  expect(waiting.getByText("Which rate?")).toBeTruthy();
  expect(waiting.getByLabelText("Answer")).toBeTruthy();
  expect(page().getByLabelText("Message to 1 reader")).toBeTruthy();

  follow(anAgent("a", null, { state: "finished" }));
  expect(page().queryByRole("region", { name: "Waiting for you" })).toBeNull();
  expect(page().getByText("The agent 1 reader is at its end. It takes no message.")).toBeTruthy();
});

test("a run that the server does not know is said", async () => {
  await open();
  act(() => {
    FakeSocket.to("/api/live/runs/one?after=0").end(4404);
  });
  expect(page().getByRole("alert").textContent).toContain("no run with this id");
});
