import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Agent, Event } from "../api/types";
import { ChangesProvider } from "../live/changes";
import { RunView } from "./RunView";
import { aProject, aRun, anAgent, join, settle } from "../live/fakeServer";
import { FakeSocket, installFakeSocket } from "../live/fakeSocket";

function requested(position: number, agentId: string): Event {
  return {
    position,
    contract: 6,
    id: `event-${String(position)}`,
    run_id: "run",
    agent_id: agentId,
    turn: 1,
    seq: position,
    time: "2026-01-02T03:04:05Z",
    kind: "model_requested",
    data: { request: position, purpose: null },
  };
}

let answerWith: (status: number) => void;

// The acts of a run are those of its project, so the two are there from the start.
const THERE = new Map<string, unknown>([
  ["/api/runs/run", aRun("run")],
  ["/api/projects/parking", aProject("parking")],
]);

beforeEach(async () => {
  installFakeSocket();
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) => {
      const there = THERE.get(path);
      if (there !== undefined) return Promise.resolve(Response.json(there));
      return new Promise<Response>((resolve) => {
        answerWith = (status) => {
          resolve(new Response(null, { status }));
        };
      });
    }),
  );
  const page = render(<ChangesProvider>{null}</ChangesProvider>);
  await join();
  // The page opens its connection after that one, so the last one is that of the run.
  page.rerender(
    <ChangesProvider>
      <RunView runId="run" />
    </ChangesProvider>,
  );
  act(() => FakeSocket.last.onopen?.());
  await settle();
  // The tests count what a person sends, and not what the page loaded.
  vi.mocked(fetch).mockClear();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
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

/** The entries of the tree. */
function agents(): HTMLElement[] {
  const tree = within(screen.getByRole("region", { name: "Agents" }));
  return tree.getAllByRole("listitem");
}

/** What the card at the side says about an agent. */
function card(name: string): string {
  return screen.getByRole("region", { name: `The agent ${name}` }).textContent;
}

function timeline(): (string | null)[] {
  return [...document.querySelectorAll(".event")].map((item) => item.textContent);
}

test("each agent stands below the one that spawned it", () => {
  change(
    anAgent("a", null, { type: "dispatcher", state: "waiting" }),
    anAgent("b", "a", { type: "researcher", state: "waiting" }),
    anAgent("c", "b", { input_tokens: 56, output_tokens: 78 }),
    anAgent("d", "b", { state: "stopped" }),
  );
  const [root, lead, first, second] = agents();
  if (!root || !lead || !first || !second) throw new Error("An agent is missing.");
  expect(within(root).getAllByRole("listitem")).toEqual([lead, first, second]);
  expect(within(lead).getAllByRole("listitem")).toEqual([first, second]);
  expect(first.textContent).toBe("works 3 reader");
  expect(second.textContent).toBe("stopped 4 reader");
});

test("the agent that is picked is shown at the side", () => {
  change(anAgent("a", null, { state: "waiting" }), anAgent("b", "a"));
  // Until a person picks one it is the agent that works.
  expect(card("2 reader")).toContain("is working");
  expect(button("works 2 reader").getAttribute("aria-pressed")).toBe("true");
  fireEvent.click(button("waits 1 reader"));
  expect(card("1 reader")).toBe(
    "1 readerStatewaits for a resultModeldefaultTurn1Tokens12 in, 34 outCompact now",
  );
  // It stays, whoever works next.
  change(anAgent("c", "a"));
  card("1 reader");
});

test("the events of one agent are shown alone", () => {
  change(anAgent("a", null), anAgent("b", "a"));
  send(requested(1, "a"), requested(2, "b"), requested(3, "a"));
  expect(timeline()).toHaveLength(3);
  expect(timeline()[1]).toContain("2 reader");

  fireEvent.click(button("works 2 reader"));
  expect(timeline()).toHaveLength(3);
  fireEvent.click(button("Only 2 reader"));
  expect(timeline()).toHaveLength(1);
  expect(timeline()[0]).toContain("Request 2");

  fireEvent.click(button("Only 2 reader"));
  expect(timeline()).toHaveLength(3);
});

test("an agent waits for its model while another one goes on", () => {
  change(anAgent("a", null), anAgent("b", "a"));
  send(requested(1, "a"), requested(2, "a"), requested(3, "b"));
  const waiting = timeline().map((item) => item?.includes("Waiting for the answer."));
  expect(waiting).toEqual([false, true, true]);
  // Nobody waits any more once the agent was stopped.
  change(anAgent("b", "a", { state: "stopped" }));
  expect(timeline()[2]).not.toContain("Waiting");
});

test("the question of the first agent is answered", async () => {
  const asks = anAgent("a", null, { state: "waiting", question: "Which one?" });
  change(asks);
  expect(agents()[0]?.textContent).toBe("asks 1 reader");
  expect(card("1 reader")).toContain("waits for an answer");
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
  change(anAgent("a", null, { state: "waiting", question: "Which one?" }));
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
    anAgent("a", null, { state: "waiting" }),
    anAgent("b", "a", { state: "waiting", question: "Which one?" }),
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
  const waits = anAgent("b", "a", { state: "waiting", commands: [COMMAND] });
  change(anAgent("a", null, { state: "waiting" }), waits);
  expect(agents()[1]?.textContent).toBe("asks 2 reader");
  expect(card("2 reader")).toContain("waits for a verdict on a command");
  const shown = within(screen.getByRole("article", { name: "A command of 2 reader" }));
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
  change(anAgent("a", null, { state: "waiting", commands: [COMMAND, second] }));
  expect(screen.getAllByRole("button", { name: "Allow" })).toHaveLength(2);
});

test("the card of an agent says where it works and names its branch", () => {
  change(
    anAgent("a", null, { working_copy: "own", branch: "work-1" }),
    anAgent("b", "a", { working_copy: "shared" }),
  );
  expect(card("1 reader")).toContain("Works ina working copy of its ownBranchwork-1");
  fireEvent.click(button("works 2 reader"));
  expect(card("2 reader")).toContain("Works inthe working copy of an agent above");
});

function called(position: number, tool: string, given: string): Event {
  return {
    ...requested(position, "a"),
    kind: "tool_called",
    data: {
      call_id: `call-${String(position)}`,
      tool,
      arguments: { text: given, cut: false },
    },
  };
}

function checked(
  position: number,
  call: number,
  stage: "rules" | "judge" | "person",
  verdict: "allow" | "refuse" | "unsure",
): Event {
  return {
    ...requested(position, "a"),
    kind: "command_checked",
    by_user: null,
    data: {
      call_id: `call-${String(call)}`,
      stage,
      verdict,
      reason: { text: "", cut: false },
      input_tokens: 0,
      output_tokens: 0,
    },
  };
}

function returned(position: number, call: number, result: string, succeeded = true): Event {
  return {
    ...requested(position, "a"),
    kind: "tool_returned",
    by_user: null,
    data: {
      call_id: `call-${String(call)}`,
      tool: "read_file",
      succeeded,
      result: { text: result, cut: false },
    },
  };
}

test("long arguments and long results of a tool are folded", () => {
  change(anAgent("a", null));
  const long = Array.from({ length: 12 }, (_, at) => `line ${String(at)}`).join("\n");
  send(
    called(1, "read_file", '{"path":"a.txt"}'),
    returned(2, 1, "1 place was changed."),
    called(3, "fetch_project_file", JSON.stringify({ name: "a".repeat(500) })),
    returned(4, 3, long),
    called(5, "read_file", '{"path":"b.txt"}'),
    returned(6, 5, long, false),
    called(7, "list_files", "{}"),
    returned(8, 7, "There is none."),
    called(9, "read_file", '{"path":"c.json"}'),
    returned(10, 9, "a".repeat(500)),
  );
  const [short, folded, failed, bare, oneLine] = [...document.querySelectorAll(".event")];
  // A short text is shown as it is.
  expect(short?.querySelector("details")).toBeNull();
  expect(short?.textContent).toContain("Result1 place was changed.");
  const folds = [...(folded?.querySelectorAll("details") ?? [])];
  expect(folds.map((fold) => fold.querySelector("summary")?.textContent)).toEqual([
    "What it was called with",
    "Result, 12 lines",
  ]);
  expect(folds.map((fold) => fold.open)).toEqual([false, false]);
  expect(folds[1]?.textContent).toContain("line 11");
  // What went wrong is open.
  const wrong = failed?.querySelector("details");
  expect(wrong?.querySelector("summary")?.textContent).toBe("The call failed, 12 lines");
  expect(wrong?.open).toBe(true);
  // A call without arguments shows no empty box.
  expect([...(bare?.querySelectorAll("pre") ?? [])].map((one) => one.textContent)).toEqual([
    "There is none.",
  ]);
  // A single line can fill many on the page.
  expect(oneLine?.querySelector("summary")?.textContent).toBe("Result");
});

test("the commands of the agent stand at the side with who decided", () => {
  change(anAgent("a", null));
  expect(screen.queryByRole("region", { name: "Commands" })).toBeNull();
  send(
    called(1, "run_command", '{"command":"ls \u202e"}'),
    checked(2, 1, "rules", "allow"),
    called(3, "run_command", '{"command":"git push"}'),
    checked(4, 3, "person", "refuse"),
    called(5, "run_command", '{"command":"make"}'),
    checked(6, 5, "judge", "unsure"),
    called(7, "run_command", '{"command":"a text that was cut'),
    called(8, "read_file", '{"path":"a.txt"}'),
  );
  const shown = within(screen.getByRole("region", { name: "Commands" }));
  function commands() {
    return shown.getAllByRole("listitem").map((one) => one.textContent);
  }
  expect(commands()).toEqual([
    "allowed by the rules ls \\u{202e}",
    "refused by a person git push",
    "asks a person make",
    'not checked yet {"command":"a text that was cut',
  ]);
  // The person decides in a later turn.
  send({ ...checked(9, 5, "person", "allow"), turn: 2 });
  expect(commands()[2]).toBe("allowed by a person make");
  // The same id again belongs to another command.
  const again = called(10, "run_command", '{"command":"ls"}');
  if (again.kind === "tool_called") again.data.call_id = "call-5";
  send({ ...again, turn: 3 }, { ...checked(11, 5, "rules", "refuse"), turn: 3 });
  expect(commands()[2]).toBe("allowed by a person make");
  expect(commands()[4]).toBe("refused by the rules ls");
});

test("the timeline is shown under a filter", () => {
  change(anAgent("a", null));
  send(
    requested(1, "a"),
    {
      ...requested(2, "a"),
      kind: "message_taken",
      by_user: null,
      data: { id: "m", text: { text: "Use euros.", cut: false } },
    },
    called(3, "run_command", '{"command":"make"}'),
    called(4, "read_file", '{"path":"a.txt"}'),
  );
  const counts = ["Messages", "Tools", "Commands", "All"].map((name) => {
    fireEvent.click(button(name));
    return timeline().length;
  });
  expect(counts).toEqual([1, 2, 1, 4]);
});

test("a message is sent to the agent that is picked", async () => {
  const waits = anAgent("a", null, { state: "waiting" });
  change(waits, anAgent("b", "a", { state: "finished" }));
  const field = screen.getByLabelText<HTMLInputElement>("Message to 1 reader");
  fireEvent.change(field, { target: { value: "Use euros." } });
  fireEvent.click(button("Send"));
  expect(fetch).toHaveBeenCalledExactlyOnceWith(
    "/api/agents/a/messages",
    expect.objectContaining({ method: "POST", body: '{"text":"Use euros."}' }),
  );
  await reply(204);
  expect(field.value).toBe("");
  const time = "2026-01-02T03:04:05Z";
  change({ ...waits, messages: [{ id: "m", text: "Use euros.", time, by_user: null }] });
  const list = screen.getByRole("list", { name: "On the way" });
  expect(list.textContent).toContain("Use euros.");
  // The agent has taken it.
  change(waits);
  expect(screen.queryByRole("list", { name: "On the way" })).toBeNull();
  // One at its end takes none.
  fireEvent.click(button("finished 2 reader"));
  expect(screen.queryByLabelText(/Message to/)).toBeNull();
});

test("a run is stopped, and one at its end has no button for it", async () => {
  change(anAgent("a", null));
  fireEvent.click(button("Stop the run"));
  expect(fetch).toHaveBeenCalledExactlyOnceWith(
    "/api/runs/run/stop",
    expect.objectContaining({ method: "POST" }),
  );
  await reply(500);
  expect(screen.getByRole("alert").textContent).toContain("could not be stopped");
  fireEvent.click(button("Stop the run"));
  await reply(200);
  change(anAgent("a", null, { state: "stopped" }));
  expect(screen.queryByRole("button", { name: "Stop the run" })).toBeNull();
});
