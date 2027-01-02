import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Agent, Event } from "../api/types";
import { App } from "../App";
import { FakeServer, aChat, aProject, aRun, anAgent, join } from "../live/fakeServer";
import { FakeSocket } from "../live/fakeSocket";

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

function at(position: number) {
  return {
    position,
    contract: 6 as const,
    id: `event-${String(position)}`,
    run_id: "one",
    agent_id: "a",
    turn: 1,
    seq: position,
    time: "2026-01-02T03:04:05Z",
  };
}

function started(task: string): Event {
  return {
    ...at(1),
    kind: "agent_started",
    data: {
      agent: "reader",
      model: "default",
      task: { text: task, cut: false },
      record: null,
      from_memory: null,
      attachments: null,
    },
  };
}

function answered(position: number, text: string, tools: string[] = []): Event {
  return {
    ...at(position),
    kind: "model_responded",
    data: {
      text: { text, cut: false },
      tools,
      tools_cut: false,
      input_tokens: 1200,
      output_tokens: 80,
      cache_read_tokens: 0,
      cache_write_tokens: 0,
      thinking_tokens: 0,
      context_window: 200_000,
      compacts_at: null,
    },
  };
}

function finished(position: number, text: string, cut = false): Event {
  return {
    ...at(position),
    kind: "agent_finished",
    data: {
      result: { text, cut },
      outcome: null,
      requests: 2,
      input_tokens: 2400,
      output_tokens: 160,
    },
  };
}

function entry(title: string) {
  return page().getByText(title).closest<HTMLElement>(".event");
}

test("a run that writes the directory of a memory leads to that memory", async () => {
  const run = aRun("one", {
    purpose: "directory",
    thread_id: "u",
    place: 4,
    thread: "Upkeep",
    project_id: "p",
    project: "parking",
  });
  server.gives.set("/api/runs/one", run);
  await open();
  // No list has its thread, so nothing leads there.
  expect(page().getByRole("link", { name: "Memory" }).getAttribute("href")).toBe(
    "#/projects/p/memory",
  );
  expect(page().queryByRole("link", { name: "Upkeep" })).toBeNull();
});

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

test("a run that ended before it began says that no agent read its task", async () => {
  server.gives.set("/api/runs/one", aRun("one", { state: "stopped" }));
  await open();
  follow(anAgent("a", null, { state: "stopped", turn: 0 }));
  const words = "The run ended before it began. No agent read the task.";
  expect(page().getByText(words)).toBeTruthy();
  // The events of an agent that worked come one after the other.
  follow(anAgent("a", null, { state: "stopped", turn: 1 }));
  expect(page().queryByText(words)).toBeNull();
});

/** A run of a chat, which belongs to no project. */
const OF_CHAT = aRun("one", {
  thread_id: "talk",
  thread: "Fees of the car park",
  place: 2,
  project_id: null,
  project: null,
});

test("the way to a run of a chat leads through its chat", async () => {
  server.gives.set("/api/runs/one", OF_CHAT);
  await open();
  const path = within(page().getByRole("navigation", { name: "Path" }));
  expect(path.getAllByRole("link").map((one) => [one.textContent, one.getAttribute("href")])).toEqual([
    ["Overview", "#/overview"],
    ["Chats", "#/chats"],
    ["Fees of the car park", "#/chats/talk"],
  ]);
  // The server knows a chat as no thread and would refuse the question.
  expect(server.asked).not.toContain("/api/threads/talk");
});

test("the agent of a chat takes no message on the page of its run", async () => {
  server.gives.set("/api/runs/one", OF_CHAT);
  server.gives.set("/api/chats/talk", aChat("talk"));
  await open();
  follow(anAgent("a", null, { state: "working", turn: 1 }));
  const line = page().getByText(/^The agent of a chat takes no message here/);
  expect(line.textContent).toBe(
    "The agent of a chat takes no message here. Write the next text into the chat.",
  );
  expect(line.querySelector("a")?.getAttribute("href")).toBe("#/chats/talk");
  expect(page().queryByRole("textbox")).toBeNull();
});

test("what waits in a run stands above the field, and the head says that it asks", async () => {
  server.gives.set("/api/runs/one", aRun("one", { state: "running" }));
  await open();
  const path = page().getByRole("navigation", { name: "Path" });
  expect(path.textContent).toBe("Overview / parking / Threads / thread fees / Run 1");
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

test("the result of an agent stands in the timeline once, and formatted", async () => {
  server.gives.set("/api/runs/one", aRun("one", { state: "running" }));
  await open();
  const result = "**Done.** All tests pass.\n\n- `fees.py`";
  follow(anAgent("a", null), started("task one"), answered(2, result));
  // The agent goes on or ends here. Nobody knows yet, so it is an answer like any other.
  const said = page().getByText("Done.");
  expect(said.tagName).toBe("STRONG");
  expect(said.closest(".event")).toBe(entry("The model answered"));

  follow(finished(3, result));
  const answer = entry("The model answered");
  expect(answer?.querySelector(".formatted")).toBeNull();
  expect(answer?.textContent).toContain("This is the result of the agent.");
  expect(answer?.textContent).toContain(`${(1200).toLocaleString()} in, 80 out`);
  const end = entry("The agent finished");
  expect(end?.querySelector("pre")).toBeNull();
  expect(end?.querySelector("strong + time")).toBeTruthy();
  expect(page().getByText("Done.").tagName).toBe("STRONG");
  expect(page().getByText("fees.py").tagName).toBe("CODE");
  expect(end?.textContent).not.toContain("cut off");
});

test("an answer that is not the result keeps its text, and a cut result says so", async () => {
  server.gives.set("/api/runs/one", aRun("one", { state: "finished" }));
  await open();
  follow(
    anAgent("a", null, { state: "finished" }),
    started("task one"),
    answered(2, "I read the code first.", ["read_file"]),
    answered(3, "", ["end_run"]),
    finished(4, "The fees are right.", true),
  );
  expect(page().getByText("I read the code first.").tagName).toBe("P");
  expect(page().queryByText(/This is the result of the agent/)).toBeNull();
  const end = entry("The agent finished");
  expect(end?.textContent).toContain("The fees are right.");
  expect(end?.textContent).toContain("The end of this text was cut off.");
});

test("what a model says between its calls is formatted by the rules of an answer", async () => {
  server.gives.set("/api/runs/one", aRun("one", { state: "running" }));
  await open();
  const said =
    "I read `fees.py` and [the rates](https://example.org/rates).\n\n" +
    "![A chart](https://example.org/a.png) <b>12\u202e</b>";
  follow(anAgent("a", null), started("task one"), answered(2, said, ["read_file"]));
  const words = entry("The model answered")?.querySelector(".formatted");
  expect(words?.querySelector("code")?.textContent).toBe("fees.py");
  expect(words?.querySelector("a")?.getAttribute("href")).toBe("https://example.org/rates");
  expect(words?.querySelector("img, b")).toBeNull();
  // What nobody sees is written out, as everywhere in the timeline.
  expect(words?.textContent).toContain(
    "A chart (https://example.org/a.png) <b>12\\u{202e}</b>",
  );
});

test("a run that the server does not know is said", async () => {
  await open();
  act(() => {
    FakeSocket.to("/api/live/runs/one?after=0").end(4404);
  });
  expect(page().getByRole("alert").textContent).toContain("no run with this id");
});

test("nobody writes to the agent whose text goes to the Git server", async () => {
  const run = aRun("one", {
    project_id: "parking",
    project: "parking",
    thread_id: "cars",
    thread: "Count cars",
    place: 2,
    purpose: "request_to_merge",
    state: "running",
  });
  server.gives.set("/api/runs/one", run);
  await open();
  follow(anAgent("a", null, { state: "working", turn: 1, compaction_wish: null }));
  expect(page().getByText(/^Nobody can write to this agent\./)).toBeTruthy();
  expect(page().queryByRole("textbox")).toBeNull();
  // It can be compacted, without words on what to keep.
  fireEvent.click(page().getByRole("button", { name: /^Compact the history of/ }));
  expect(page().getByRole("button", { name: "Compact" })).toBeTruthy();
  expect(page().queryByLabelText("What to keep")).toBeNull();
});
