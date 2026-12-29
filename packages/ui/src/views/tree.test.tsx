import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Agent, Event } from "../api/types";
import { App } from "../App";
import { FakeSocket, installFakeSocket } from "../live/fakeSocket";

function agent(id: string, parent: string | null, changes: Partial<Agent> = {}): Agent {
  return {
    id,
    parent_id: parent,
    type: "reader",
    model: "default",
    task: "Read it.",
    state: "working",
    turn: 1,
    input_tokens: 12,
    output_tokens: 34,
    question: null,
    commands: [],
    working_copy: null,
    branch: null,
    created_at: "2026-01-02T03:04:05Z",
    ...changes,
  };
}

function requested(position: number, agentId: string): Event {
  return {
    position,
    contract: 3,
    id: `event-${String(position)}`,
    run_id: "run",
    agent_id: agentId,
    turn: 1,
    seq: position,
    time: "2026-01-02T03:04:05Z",
    kind: "model_requested",
    data: { request: position },
  };
}

let answerWith: (status: number) => void;

beforeEach(() => {
  installFakeSocket();
  vi.stubGlobal(
    "fetch",
    vi.fn(
      () =>
        new Promise<Response>((resolve) => {
          answerWith = (status) => {
            resolve(new Response(null, { status }));
          };
        }),
    ),
  );
  window.location.hash = "#/runs/run";
  render(<App />);
  act(() => FakeSocket.last.onopen?.());
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

function change(...agents: Agent[]) {
  act(() => {
    for (const one of agents) {
      FakeSocket.last.send({ kind: "agent_changed", agent: one });
    }
  });
}

function send(...events: Event[]) {
  act(() => {
    for (const event of events) FakeSocket.last.send(event);
  });
}

async function reply(status: number) {
  await act(async () => {
    answerWith(status);
    await new Promise((resolve) => setTimeout(resolve, 0));
  });
}

function button(name: string): HTMLButtonElement {
  return screen.getByRole<HTMLButtonElement>("button", { name });
}

function timeline(): (string | null)[] {
  return [...document.querySelectorAll(".event")].map((item) => item.textContent);
}

test("each agent stands below the one that spawned it", () => {
  change(
    agent("a", null, { type: "dispatcher", state: "waiting" }),
    agent("b", "a", { type: "researcher", state: "waiting" }),
    agent("c", "b", { input_tokens: 56, output_tokens: 78 }),
    agent("d", "b", { state: "stopped" }),
  );
  const [root, lead, first, second] = screen.getAllByRole("listitem");
  if (!root || !lead || !first || !second) throw new Error("An agent is missing.");
  expect(within(root).getAllByRole("listitem")).toEqual([lead, first, second]);
  expect(within(lead).getAllByRole("listitem")).toEqual([first, second]);
  expect(first.textContent).toBe("3 reader is working Tokens: 56 in, 78 out");
  expect(second.textContent).toContain("4 reader was stopped");
});

test("the events of one agent are shown alone when it is chosen", () => {
  change(agent("a", null), agent("b", "a"));
  send(requested(1, "a"), requested(2, "b"), requested(3, "a"));
  expect(timeline()).toHaveLength(3);
  expect(timeline()[1]).toContain("2 reader");

  fireEvent.click(button("2 reader"));
  expect(button("2 reader").getAttribute("aria-pressed")).toBe("true");
  expect(timeline()).toHaveLength(1);
  expect(timeline()[0]).toContain("Request 2");

  fireEvent.click(button("Show all events"));
  expect(timeline()).toHaveLength(3);
});

test("an agent waits for its model while another one goes on", () => {
  change(agent("a", null), agent("b", "a"));
  send(requested(1, "a"), requested(2, "a"), requested(3, "b"));
  const waiting = timeline().map((item) => item?.includes("Waiting for the answer."));
  expect(waiting).toEqual([false, true, true]);
  // Nobody waits any more once the agent was stopped.
  change(agent("b", "a", { state: "stopped" }));
  expect(timeline()[2]).not.toContain("Waiting");
});

test("the question of the first agent is answered", async () => {
  const asks = agent("a", null, { state: "waiting", question: "Which one?" });
  change(asks);
  expect(screen.getAllByRole("listitem")[0]?.textContent).toContain(
    "waits for an answer",
  );
  expect(document.body.textContent).toContain("Which one?");
  const field = screen.getByLabelText<HTMLTextAreaElement>("Answer");
  expect(button("Send the answer").disabled).toBe(true);
  fireEvent.change(field, { target: { value: "The first." } });
  fireEvent.click(button("Send the answer"));
  expect(fetch).toHaveBeenCalledExactlyOnceWith(
    "/api/agents/a/answer",
    expect.objectContaining({ method: "POST", body: '{"answer":"The first."}' }),
  );
  await reply(204);
  expect(button("Send the answer").disabled).toBe(true);

  change({ ...asks, question: null, state: "ready" });
  expect(screen.queryByLabelText("Answer")).toBeNull();
  // The next question begins with an empty field.
  change({ ...asks, question: "And now?" });
  const next = screen.getByLabelText<HTMLTextAreaElement>("Answer");
  expect(next.value).toBe("");
  // Also when the server has nothing to say between the two.
  fireEvent.change(next, { target: { value: "Something." } });
  change({ ...asks, question: "And then?" });
  expect(screen.getByLabelText<HTMLTextAreaElement>("Answer").value).toBe("");
});

test("an answer that cannot be sent stays in its field", async () => {
  change(agent("a", null, { state: "waiting", question: "Which one?" }));
  const field = screen.getByLabelText<HTMLTextAreaElement>("Answer");
  fireEvent.change(field, { target: { value: "The first." } });
  fireEvent.click(button("Send the answer"));
  await reply(409);
  expect(screen.getByRole("alert").textContent).toContain("could not be sent");
  expect(field.value).toBe("The first.");
  expect(button("Send the answer").disabled).toBe(false);
});

test("the question of another agent is not for a person", () => {
  change(
    agent("a", null, { state: "waiting" }),
    agent("b", "a", { state: "waiting", question: "Which one?" }),
  );
  expect(screen.queryByLabelText("Answer")).toBeNull();
});

const COMMAND = {
  step: 2,
  call_id: "call",
  command: "rm -r build\necho \u202edone",
  reason: "It removes a folder.",
};

test("a person allows or refuses a command of any agent", async () => {
  const waits = agent("b", "a", { state: "waiting", commands: [COMMAND] });
  change(agent("a", null, { state: "waiting" }), waits);
  expect(screen.getAllByRole("listitem")[1]?.textContent).toContain(
    "waits for a verdict on a command",
  );
  const shown = within(screen.getByRole("region", { name: "A command of 2 reader" }));
  // A character that turns the order of others around is written out.
  expect(shown.getByText(/rm -r build/).textContent).toBe(
    "rm -r build\necho \\u{202e}done",
  );
  shown.getByText("It removes a folder.");
  fireEvent.click(button("Refuse"));
  expect(fetch).toHaveBeenCalledExactlyOnceWith(
    "/api/agents/b/verdict",
    expect.objectContaining({
      method: "POST",
      body: '{"step":2,"call_id":"call","verdict":"refuse"}',
    }),
  );
  expect(button("Allow").disabled).toBe(true);
  await reply(409);
  expect(screen.getByRole("alert").textContent).toContain("could not be sent");
  fireEvent.click(button("Allow"));
  expect(fetch).toHaveBeenLastCalledWith(
    "/api/agents/b/verdict",
    expect.objectContaining({
      body: '{"step":2,"call_id":"call","verdict":"allow"}',
    }),
  );
  await reply(204);
  change({ ...waits, state: "ready", commands: [] });
  expect(screen.queryByRole("button", { name: "Allow" })).toBeNull();
});

test("a person decides on each of several commands", () => {
  const second = { ...COMMAND, call_id: "other", command: "make" };
  change(agent("a", null, { state: "waiting", commands: [COMMAND, second] }));
  expect(screen.getAllByRole("button", { name: "Allow" })).toHaveLength(2);
});

test("the tree shows the working copy of an agent and its branch", () => {
  change(
    agent("a", null, { working_copy: "own", branch: "work-1" }),
    agent("b", "a", { working_copy: "shared" }),
  );
  const [root, shared] = screen.getAllByRole("listitem");
  expect(root?.textContent).toContain(
    "in a working copy of its own, stored in the branch work-1",
  );
  expect(shared?.textContent).toContain("in the working copy of an agent above");
});

test("a run is stopped, and one at its end has no button for it", async () => {
  change(agent("a", null));
  fireEvent.click(button("Stop the run"));
  expect(fetch).toHaveBeenCalledExactlyOnceWith(
    "/api/runs/run/stop",
    expect.objectContaining({ method: "POST" }),
  );
  await reply(500);
  expect(screen.getByRole("alert").textContent).toContain("could not be stopped");
  fireEvent.click(button("Stop the run"));
  await reply(200);
  change(agent("a", null, { state: "stopped" }));
  expect(screen.queryByRole("button", { name: "Stop the run" })).toBeNull();
});
