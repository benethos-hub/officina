// An agent whose model gives no answer for long is paused. The server lets it go on later.

import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Agent, Chat, Event, NamedUser } from "../api/types";
import { App } from "../App";
import {
  FakeServer,
  aPausedAgent,
  aProject,
  aRun,
  aRunOf,
  aThread,
  anAgent,
  join,
  settle,
} from "../live/fakeServer";
import { FakeSocket } from "../live/fakeSocket";

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
  server.gives.set("/api/runs/one", aRun("one", { state: "running" }));
  // The acts of a run are those of its project, so the server gives it.
  server.gives.set("/api/projects/parking", aProject("parking"));
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

/** Open the page of the run with what the server sends about it. */
async function open(...sent: (Event | Agent)[]) {
  await openAt("#/runs/one");
  follow(...sent);
}

async function openAt(address: string) {
  window.location.hash = address;
  render(<App />);
  await join();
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

test("a pause that waits for a person says what to do and names no time", async () => {
  await open(aPausedAgent("a", null, { pause_reason: "money", goes_on_at: null }));
  expect(card().getByRole("status").textContent).toBe(
    "The money for the model is used up." +
      `The model has given no answer since ${said("2026-01-02T03:14:05Z")}.` +
      " Raise the limit or add money, then let the work go on." +
      "Go on now",
  );
  fireEvent.click(goOn());
  await settle();
  expect(server.sent).toEqual([{ method: "POST", path: GO_ON, body: undefined }]);
  // Somebody is asked now, so the mark has the colour of that.
  const tree = within(page().getByRole("region", { name: "Agents" }));
  expect(tree.getByText("paused").className).toBe("chip wait");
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

function at(position: number) {
  return {
    position,
    contract: 6 as const,
    id: `event-${String(position)}`,
    run_id: "one",
    agent_id: "a",
    turn: position,
    seq: position,
    time: "2026-01-02T03:14:05Z",
  };
}

const ANSWER = "The model did not answer. The status was 503 (ModelHTTPError).";

function paused(position: number): Event {
  const data = {
    reason: "provider_away" as const,
    error: "ModelHTTPError",
    message: { text: ANSWER, cut: false },
  };
  return { ...at(position), kind: "agent_paused", data };
}

function wentOn(
  position: number,
  reason: "pause_over" | "worker_lost" = "pause_over",
): Event {
  return { ...at(position), kind: "agent_went_on", data: { reason } };
}

/** The words of each entry of the timeline. */
function entries(): string[] {
  return [...document.querySelectorAll(".event")].map((one) =>
    [...one.querySelectorAll("strong, p, pre")].map((part) => part.textContent).join(" "),
  );
}

const PAUSED =
  "The agent paused, since the provider of its model was away" +
  ` The last error was ModelHTTPError. The agent goes on later by itself. ${ANSWER}`;

/** What the timeline says when a pause ends. */
function ended(how: string): string {
  return `The agent goes on ${how} It goes on after the last stored step.`;
}

test("the timeline has a pause among the messages, with its error", async () => {
  await open(aPausedAgent("a", null), paused(1));
  expect(entries()).toEqual([PAUSED]);
  fireEvent.click(page().getByRole("button", { name: "Tools" }));
  expect(entries()).toEqual([]);
  fireEvent.click(page().getByRole("button", { name: "Messages" }));
  expect(entries()).toEqual([PAUSED]);
});

test("the timeline says why an agent paused that waits for a person", async () => {
  const event = paused(1);
  if (event.kind !== "agent_paused") throw new Error("This is no pause.");
  await open({ ...event, data: { ...event.data, reason: "key" } });
  expect(entries()).toEqual([
    "The agent paused, since the key for its model was refused" +
      " The last error was ModelHTTPError. The agent waits until a person lets it go on." +
      ` ${ANSWER}`,
  ]);
});

test("the newest end of a pause names the person who ended it", async () => {
  const KIM: NamedUser = { id: "u2", name: "Kim" };
  const ADA: NamedUser = { id: "u3", name: "Ada" };
  const over = ended("Its pause is over.");
  const ends = () => entries().filter((one) => one.startsWith("The agent goes on"));
  await open(
    anAgent("a", null, { went_on_by_user: KIM }),
    ...[paused(1), wentOn(2), paused(3), wentOn(4)],
  );
  expect(ends()).toEqual([over, ended("Kim ended its pause.")]);

  // In the next pause Kim still is the one who ended the last.
  follow(paused(5), aPausedAgent("a", null, { went_on_by_user: KIM }));
  expect(ends()).toEqual([over, ended("Kim ended its pause.")]);
  // Ada ends this one. Its event comes when a worker has taken the agent.
  follow(anAgent("a", null, { state: "ready", went_on_by_user: ADA }));
  expect(ends()).toEqual([over, over]);
  follow(wentOn(6));
  expect(ends()).toEqual([over, over, ended("Ada ended its pause.")]);

  // An agent also goes on after its worker was lost. Nobody did that.
  follow(wentOn(7, "worker_lost"));
  const lost =
    "The agent goes on Another worker takes over after the last stored step.";
  expect(ends()).toEqual([over, over, ended("Ada ended its pause."), lost]);

  // The server ends a pause without a name.
  follow(paused(8), wentOn(9), anAgent("a", null));
  expect(ends()).toEqual([over, over, over, lost, over]);
});

/** The same run in a thread, in the console of its project and in a chat. */
function giveEverywhere() {
  const run = aRunOf("line", 1, { id: "one", state: "running" });
  const work = aThread("line", { kind: "work" });
  const talk = aThread("talk", { kind: "console" });
  const chat: Chat = {
    id: "line",
    title: "How many cars are there?",
    opened_at: "2026-01-02T03:04:05Z",
    opened_by_user: null,
    access: "owner",
    runs: [run],
  };
  server.gives.set("/api/projects/parking", aProject("parking"));
  server.gives.set("/api/projects/parking/threads", [work, talk]);
  server.gives.set("/api/threads/line", work);
  server.gives.set("/api/threads/line/runs", [run]);
  server.gives.set("/api/threads/talk", talk);
  server.gives.set("/api/threads/talk/runs", [run]);
  server.gives.set("/api/chats/line", chat);
}

test.each([
  ["a thread", "#/threads/line"],
  ["the console", "#/projects/parking"],
  ["a chat", "#/chats/line"],
])("a pause has the same text and button in %s", async (_, address) => {
  giveEverywhere();
  await openAt(address);
  const line = (name: string) => page().queryByRole("note", { name: `Progress of ${name}` });
  const pauses = () => page().queryAllByRole("status").map((one) => one.textContent);
  follow(anAgent("a", null));
  expect(pauses()).toEqual([]);
  expect(line("1 reader")).toBeNull();

  // Its name stands above, also when nothing else is known of it.
  follow(aPausedAgent("a", null));
  expect(line("1 reader")?.textContent).toBe("1 reader");
  expect(pauses()).toEqual([`${PAUSE}Go on now`]);
  fireEvent.click(page().getByRole("button", { name: "Let 1 reader go on now" }));
  await settle();
  expect(server.sent).toEqual([{ method: "POST", path: GO_ON, body: undefined }]);
  expect(pauses()).toEqual([`${PAUSE}Go on now`]);
  follow(anAgent("a", null, { state: "working" }));
  expect(pauses()).toEqual([]);
  expect(line("1 reader")).toBeNull();

  // Of several at work the one alone that is paused.
  follow(anAgent("a", null, { state: "waiting" }), aPausedAgent("b", "a"), anAgent("c", "a"));
  expect(pauses()).toEqual([`${PAUSE}Go on now`]);
  expect(line("2 reader")?.nextElementSibling?.textContent).toBe(`${PAUSE}Go on now`);
  expect(line("3 reader")).toBeNull();
});
