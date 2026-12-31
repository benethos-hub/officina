// An agent whose model gives no answer for long is paused. The server lets it go on later.

import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Agent, Event } from "../api/types";
import { App } from "../App";
import { FakeServer, aPausedAgent, aRun, anAgent, join, settle } from "../live/fakeServer";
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

const GO_ON = "/api/agents/a/go-on";
const PAUSE =
  `The model has given no answer since ${said("2026-01-02T03:14:05Z")}.` +
  ` The work goes on by itself at ${said("2026-01-02T03:24:35Z")}.`;

/** A time as every page writes it. */
function said(time: string): string {
  return new Date(time).toLocaleString();
}

function card() {
  return within(page().getByRole("region", { name: "The agent 1 reader" }));
}

function goOn(): HTMLButtonElement {
  return card().getByRole("button", { name: "Let 1 reader go on now" });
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

test("a person reads why an agent is paused and until when, and lets it go on", async () => {
  await open(aPausedAgent("a", null));
  expect(card().getByRole("status").textContent).toBe(`${PAUSE}Go on now`);
  expect(card().getByText("is paused")).toBeTruthy();
  fireEvent.click(goOn());
  await settle();
  expect(server.sent).toEqual([{ method: "POST", path: GO_ON, body: undefined }]);
  // The server says how the agent stands. The page does not guess it.
  expect(card().getByText("is paused")).toBeTruthy();

  follow(anAgent("a", null, { state: "ready", paused_since: "2026-01-02T03:14:05Z" }));
  expect(card().getByText("waits for a worker")).toBeTruthy();
  expect(card().queryByRole("status")).toBeNull();
  follow(anAgent("a", null, { state: "working", paused_since: "2026-01-02T03:14:05Z" }));
  expect(card().getByText("is working")).toBeTruthy();
  expect(card().queryByRole("button", { name: /go on now$/ })).toBeNull();
});

test("a pause that was over before is no error, and the next one begins anew", async () => {
  await open(aPausedAgent("a", null));
  const detail = "The agent is not paused any more.";
  server.answers.set(GO_ON, { status: 409, body: { detail } });
  fireEvent.click(goOn());
  await settle();
  expect(card().getByRole("status").textContent).toBe("The pause is over already.");
  expect(card().queryByRole("alert")).toBeNull();

  // The page can miss that the agent went on, as while its connection was lost.
  follow(aPausedAgent("a", null, { goes_on_at: "2026-01-02T03:45:10Z" }));
  expect(card().getByRole("status").textContent).toContain(said("2026-01-02T03:45:10Z"));
  expect(goOn().disabled).toBe(false);
});

test("a refusal and a lost connection show below the button, which stays", async () => {
  await open(aPausedAgent("a", null));
  const detail = "There is no agent with this id.";
  server.answers.set(GO_ON, { status: 404, body: { detail } });
  fireEvent.click(goOn());
  await settle();
  expect(card().getByRole("alert").textContent).toBe(detail);
  vi.stubGlobal("fetch", () => Promise.reject(new TypeError("Failed to fetch")));
  fireEvent.click(goOn());
  await settle();
  expect(card().getByRole("alert").textContent).toBe("The server cannot be reached.");
  expect(card().getByRole("status").textContent).toContain(PAUSE);
  expect(goOn().disabled).toBe(false);
});

test("the card shows the pause of the agent that is picked alone", async () => {
  await open(
    anAgent("a", null, { state: "waiting" }),
    aPausedAgent("b", "a"),
    aPausedAgent("c", "a", { goes_on_at: "2026-01-02T03:45:10Z" }),
  );
  const pause = () => page().getByRole("status").textContent;
  expect(pause()).toBe(`${PAUSE}Go on now`);
  server.answers.set("/api/agents/b/go-on", { status: 409, body: null });
  fireEvent.click(page().getByRole("button", { name: "Let 2 reader go on now" }));
  await settle();
  expect(pause()).toBe("The pause is over already.");
  fireEvent.click(page().getByRole("button", { name: "paused 3 reader" }));
  expect(pause()).toContain(said("2026-01-02T03:45:10Z"));
  fireEvent.click(page().getByRole("button", { name: "waits 1 reader" }));
  expect(page().queryByRole("status")).toBeNull();
});
