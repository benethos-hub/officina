import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Agent, Event, Text } from "../api/types";
import type { Outcome } from "../views/outcome";
import { RunView } from "../views/RunView";
import { mergeAgent, mergeEvents, pairResults } from "./events";
import { anAgent } from "./fakeServer";
import { FakeSocket, installFakeSocket } from "./fakeSocket";

function text(value: string, cut = false): Text {
  return { text: value, cut };
}

function frame(position: number) {
  return {
    position,
    contract: 6 as const,
    id: `event-${String(position)}`,
    run_id: "run",
    agent_id: "agent",
    turn: 1,
    seq: position,
    time: "2026-01-02T03:04:05Z",
  };
}

function requested(position: number): Event {
  return {
    ...frame(position),
    kind: "model_requested",
    data: { request: position },
  };
}

const READS = '{"path":"a.txt"}';

function called(position: number, callId: string, call = READS): Event {
  return {
    ...frame(position),
    kind: "tool_called",
    data: {
      call_id: callId,
      tool: "read_file",
      arguments: text(call),
    },
  };
}

function returned(position: number, callId: string, result = "words"): Event {
  return {
    ...frame(position),
    kind: "tool_returned",
    data: {
      call_id: callId,
      tool: "read_file",
      succeeded: true,
      result: text(result),
    },
  };
}

function positions(events: Event[]): number[] {
  return events.map((event) => event.position);
}

test("a known position is ignored", () => {
  const known = [requested(1), requested(2)];
  expect(mergeEvents(known, [requested(2)])).toBe(known);
});

test("the next event goes to the end", () => {
  expect(positions(mergeEvents([], [requested(4)]))).toEqual([4]);
  expect(positions(mergeEvents([requested(4)], [requested(9)]))).toEqual([4, 9]);
});

test("events out of order end up in order", () => {
  const merged = mergeEvents(
    [requested(2)],
    [requested(9), requested(1), requested(4)],
  );
  expect(positions(merged)).toEqual([1, 2, 4, 9]);
});

test("a join after a gap adds only the new events", () => {
  const known = [requested(1), requested(2)];
  const merged = mergeEvents(known, [2, 3, 4].map(requested));
  expect(positions(merged)).toEqual([1, 2, 3, 4]);
  expect(merged[1]).toBe(known[1]);
});

test("a result is paired with its call by the id", () => {
  const events = [
    called(1, "a"),
    called(2, "b"),
    returned(3, "b"),
    returned(4, "a"),
  ];
  const pairs = [...pairResults(events)].map(([call, result]) => [
    call,
    result.position,
  ]);
  expect(pairs).toEqual([
    [2, 3],
    [1, 4],
  ]);
});

test("an id that is used again belongs to the oldest call without a result", () => {
  const events = [
    called(1, "a"),
    returned(2, "a"),
    called(3, "a"),
    returned(4, "a"),
  ];
  const pairs = [...pairResults(events)].map(([call, result]) => [
    call,
    result.position,
  ]);
  expect(pairs).toEqual([
    [1, 2],
    [3, 4],
  ]);
});

test("a result does not belong to a call of an earlier turn", () => {
  const events = [called(1, "a"), { ...called(2, "a"), turn: 2 }];
  const pairs = pairResults([...events, { ...returned(3, "a"), turn: 2 }]);
  expect([...pairs.keys()]).toEqual([2]);
});

function agent(id: string, state: Agent["state"] = "ready"): Agent {
  return anAgent(id, null, { state });
}

test("a changed agent stays in its place and a new one goes to the end", () => {
  const agents = [agent("a"), agent("b")];
  expect(mergeAgent(agents, agent("a", "working"))).toEqual([
    agent("a", "working"),
    agent("b"),
  ]);
  expect(mergeAgent(agents, agent("c"))).toEqual([...agents, agent("c")]);
});

beforeEach(() => {
  installFakeSocket();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function show(...events: Event[]) {
  render(<RunView runId="run" />);
  act(() => {
    FakeSocket.last.onopen?.();
    for (const event of events) FakeSocket.last.send(event);
  });
}

function shown(): string[] {
  return [...document.querySelectorAll(".event")].map((item) => item.textContent);
}

const tokens = { input_tokens: 12, output_tokens: 34 };

const each: [string, Event, string[]][] = [
  [
    "agent_started",
    {
      ...frame(1),
      kind: "agent_started",
      data: {
        agent: "reader",
        model: "small",
        task: text("Read it."),
        record: text("Run 1 found a.txt."),
        from_memory: text("- 20, decision: Keep whole cents."),
        attachments: text("- Files: fees.csv (text/csv, 2 kB)."),
      },
    },
    [
      "reader",
      "small",
      // In the order in which the model reads it.
      "Read it.What it was told about the attachments- Files: fees.csv (text/csv, 2 kB)." +
        "What came with it from the memory- 20, decision: Keep whole cents." +
        "What it was told about earlier runsRun 1 found a.txt.",
    ],
  ],
  [
    "agent_went_on",
    { ...frame(1), kind: "agent_went_on", data: { reason: "worker_lost" } },
    ["goes on", "Another worker"],
  ],
  [
    "agent_went_on after a stop",
    { ...frame(1), kind: "agent_went_on", data: { reason: "worker_stopped" } },
    ["goes on", "Its worker was stopped."],
  ],
  [
    "agent_waits",
    {
      ...frame(1),
      kind: "agent_waits",
      data: {
        calls: [
          { call_id: "a", tool: "spawn_agent", waits_for: "result" },
          { call_id: "b", tool: "run_command", waits_for: "verdict" },
        ],
      },
    },
    ["waits", "For the results of spawn_agent"],
  ],
  [
    "command_checked",
    {
      ...frame(1),
      kind: "command_checked",
      data: {
        call_id: "a",
        stage: "judge",
        verdict: "unsure",
        reason: text("It could delete files."),
        ...tokens,
      },
    },
    ["The judge is unsure", "It could delete files."],
  ],
  [
    "web_searched",
    {
      ...frame(1),
      kind: "web_searched",
      data: {
        call_id: "a",
        question: text("Which release is the newest?"),
        queries: ["newest release"],
        pages: [{ title: "Releases", address: "https://pages.example/one" }],
        ...tokens,
      },
    },
    [
      "searched the web",
      "Which release is the newest?",
      "Searched for: newest release",
      "Releases https://pages.example/one",
      "Tokens: 12 in, 34 out",
    ],
  ],
  [
    "skill_load_ended",
    {
      ...frame(1),
      kind: "skill_load_ended",
      data: {
        call_id: "a",
        skill: "word-document",
        loaded: false,
        missing: { programs: ["pandoc"], python_packages: ["python-docx"] },
      },
    },
    [
      "The agent could not load the skill word-document",
      "The image for commands lacked the program pandoc and the Python package python-docx.",
    ],
  ],
  [
    "agent_compacted",
    {
      ...frame(1),
      kind: "agent_compacted",
      data: {
        context_tokens: 80_500,
        asked_by: "limit",
        keep: null,
        summary: text("Two of three files are read."),
        messages: [],
        answers: [],
        points: [],
        skills: [],
        left_out: [],
        requests: 2,
        input_tokens: 161_000,
        cache_read_tokens: 160_000,
        output_tokens: 900,
      },
    },
    ["The history of the agent was compacted", "Two of three files are read."],
  ],
  [
    "compaction_failed",
    {
      ...frame(1),
      kind: "compaction_failed",
      data: { reason: text("No summary came."), asked_by: "limit", next_at: 88_000 },
    },
    ["could not be compacted", "No summary came."],
  ],
  [
    "compaction_not_done",
    { ...frame(1), kind: "compaction_not_done", data: { keep: "The prices." } },
    ["ended before its history was compacted", "The prices."],
  ],
  [
    "agent_reminded",
    {
      ...frame(1),
      kind: "agent_reminded",
      data: { text: text("You have not saved these files:\n- temp: fees.csv") },
    },
    ["The system reminded the agent before it ended", "- temp: fees.csv"],
  ],
  [
    "branch_stored",
    {
      ...frame(1),
      kind: "branch_stored",
      data: {
        branch: "work-1",
        commit: "0a".repeat(20),
        origin: null,
        thread: { branch: "lasting", outcome: "beside" },
      },
    },
    ["work-1", "0a".repeat(20), "lasting was not moved"],
  ],
  [
    "branch_left",
    {
      ...frame(1),
      kind: "branch_left",
      data: { branch: "work-2", commit: "0b".repeat(20), origin: null },
    },
    [
      "The branch work-2 from below is not merged into the work",
      "0b".repeat(20),
      "stays in the repository",
    ],
  ],
  [
    "copy_kept",
    { ...frame(1), kind: "copy_kept", data: { folder: "one.closing" } },
    ["could not be closed", "one.closing"],
  ],
  [
    "message_taken",
    {
      ...frame(1),
      kind: "message_taken",
      data: { id: "m", text: text("Look at b.txt.") },
    },
    ["A person wrote to the agent", "Look at b.txt."],
  ],
  [
    "message_not_taken",
    {
      ...frame(1),
      kind: "message_not_taken",
      data: { id: "m", text: text("Look at b.txt.") },
    },
    ["came too late", "Look at b.txt."],
  ],
  ["model_requested", requested(1), ["Request 1", "Waiting for the answer."]],
  [
    "model_responded",
    {
      ...frame(1),
      kind: "model_responded",
      data: {
        text: text("I look."),
        tools: ["read_file"],
        tools_cut: true,
        ...tokens,
        cache_read_tokens: 8,
        cache_write_tokens: 0,
        thinking_tokens: null,
      },
    },
    ["I look.", "Calls read_file and more", "Tokens: 12 in, 34 out"],
  ],
  [
    "tool_called",
    called(1, "a"),
    ["Tool read_file", "a.txt", "Waiting for the result."],
  ],
  [
    "tool_returned",
    returned(1, "a"),
    ["Result of the tool read_file", "words"],
  ],
  [
    "agent_finished",
    {
      ...frame(1),
      kind: "agent_finished",
      data: { result: text("Done.", true), requests: 2, ...tokens },
    },
    ["finished", "Done.", "was cut off", "Tokens: 12 in, 34 out"],
  ],
  [
    "agent_failed",
    {
      ...frame(1),
      kind: "agent_failed",
      data: { error: "RuntimeError", message: text("no answer") },
    },
    ["failed with RuntimeError", "no answer"],
  ],
];

test.each(each)(
  "the timeline shows an event of the kind %s",
  (_, event, parts) => {
    show(event);
    const [item] = shown();
    for (const part of parts) expect(item).toContain(part);
  },
);

test.each([
  ["that was told nothing else", { from_memory: null, attachments: null }],
  ["of an earlier version of the server", {}],
])("the start of an agent %s shows its task alone", (_, fields) => {
  const data = { agent: "reader", model: "small", task: text("Read it."), record: null };
  show({ ...frame(1), kind: "agent_started", data: { ...data, ...fields } });
  expect(shown()[0]).toMatch(/Read it\.$/);
});

test("the start of an agent shows the first lines of a long task", () => {
  const task = Array.from({ length: 12 }, (_, line) => `line ${String(line + 1)}`).join("\n");
  show({
    ...frame(1),
    kind: "agent_started",
    data: { agent: "reader", model: "small", task: { text: task, cut: true }, record: null },
  });
  const quoted = document.querySelector(".event > .quoted");
  expect(quoted?.querySelector(".first")?.textContent).not.toContain("line 7");
  expect(quoted?.querySelector("summary")?.textContent).toBe("The whole task, 12 lines");
  expect(quoted?.querySelector(".folded")?.textContent).toBe(task);
  // That its end is missing is said without a click.
  expect(quoted?.nextElementSibling?.className).toBe("cut");
});

test.each<[Outcome, string]>([
  [
    { kind: "joining", start_is_in: true, tests: "passed" },
    "It brought the result of the thread and the start of the project together. The tests passed.",
  ],
  [
    { kind: "joining", start_is_in: true, tests: "not_run" },
    "There are tests, and they could not run.",
  ],
  [
    { kind: "joining", start_is_in: false, tests: "none" },
    "It could not bring the result of the thread and the start of the project together.",
  ],
  [{ kind: "check", verdict: "no" }, "It found something wrong in how both"],
  [{ kind: "check", verdict: "unsure" }, "It could not say whether both"],
])("the end of an agent says how it brought a result in: %j", (outcome, words) => {
  show({
    ...frame(1),
    kind: "agent_finished",
    data: { result: text("Done."), requests: 2, ...tokens, outcome },
  });
  expect(shown()[0]).toContain(words);
  // The words of the agent stand below it.
  expect(shown()[0]).toContain("Done.");
});

test("the arguments of a call show the characters that nobody sees", () => {
  show(called(1, "a", '{"command":"ls \u202e# x"}'));
  expect(shown()[0]).toContain("ls \\u{202e}# x");
});

test("the state of the agent is shown and follows its changes", () => {
  show();
  const states: [Agent["state"], string][] = [
    ["ready", "waits for a worker"],
    ["working", "is working"],
    ["finished", "has finished"],
  ];
  for (const [state, words] of states) {
    act(() => {
      FakeSocket.last.send({ kind: "agent_changed", agent: agent("a", state) });
    });
    const card = screen.getByRole("region", { name: "The agent 1 reader" });
    expect(card.textContent).toContain(words);
    expect(card.textContent).toContain("12 in, 34 out");
  }
});

test("a result is shown with its call and nothing waits any more", () => {
  show(requested(1), called(2, "a"), returned(3, "a", "three words"));
  expect(shown()).toHaveLength(2);
  expect(shown()[1]).toContain("three words");
  expect(document.body.textContent).not.toContain("Waiting");
});

test("a new event draws no more than itself and what it changes", () => {
  show(...Array.from({ length: 40 }, (_, at) => called(at + 1, String(at))));
  // Each event that is drawn writes its time.
  const written = vi.spyOn(Date.prototype, "toLocaleString");
  act(() => {
    FakeSocket.last.send(called(41, "40"));
  });
  expect(shown()).toHaveLength(41);
  // The one before it is the newest no more.
  expect(written).toHaveBeenCalledTimes(2);
  written.mockClear();
  act(() => {
    FakeSocket.last.send(returned(42, "7", "three words"));
  });
  expect(shown()[7]).toContain("three words");
  expect(written).toHaveBeenCalledTimes(2);
  written.mockRestore();
});

test("a long run is shown whole, in parts", () => {
  show(requested(1), requested(499), requested(700));
  const parts = [...document.querySelectorAll(".timeline > .part")];
  expect(parts.map((part) => part.children.length)).toEqual([2, 1]);
  expect(shown()).toHaveLength(3);
});

test("the check of a command is shown with its call", () => {
  const check: Event = {
    ...frame(3),
    kind: "command_checked",
    data: {
      call_id: "a",
      stage: "rules",
      verdict: "allow",
      reason: text("A rule allows it: ls .*"),
      input_tokens: 0,
      output_tokens: 0,
    },
  };
  show(requested(1), called(2, "a"), check, returned(4, "a", "three words"));
  expect(shown()).toHaveLength(2);
  expect(shown()[1]).toContain("The rules allowed the command.A rule allows it: ls .*");
  expect(shown()[1]).toContain("three words");
  expect(shown()[1]).not.toContain("Tokens");
});

test("a refused command is told once", () => {
  const refused = (position: number, verdict: "refuse" | "unsure", result: string): Event[] => {
    const call_id = `call-${String(position)}`;
    const reason = text("A rule refuses it: git push.*");
    const none = { input_tokens: 0, output_tokens: 0 };
    return [
      called(position, call_id),
      {
        ...frame(position + 1),
        kind: "command_checked",
        data: { call_id, stage: "rules", verdict, reason, ...none },
      },
      {
        ...frame(position + 2),
        kind: "tool_returned",
        data: { call_id, tool: "read_file", succeeded: false, result: text(result) },
      },
    ];
  };
  const said = "The command was refused and did not run. A rule refuses it: git push.*";
  show(
    ...refused(1, "refuse", said),
    ...refused(4, "refuse", `${said} Ask a person.`),
    ...refused(7, "unsure", said),
  );
  const [once, more, unsure] = shown();
  expect(once).toMatch(/The rules refused the command\.A rule refuses it: git push\.\*$/);
  // What the result says beyond the check stays.
  expect(more).toContain("The call failed");
  expect(more).toContain("Ask a person.");
  expect(unsure).toContain("The call failed");
});

test("a lost connection is joined again after the last position", () => {
  vi.useFakeTimers();
  try {
    show(requested(4), requested(5));
    expect(FakeSocket.last.url).toBe(
      "ws://localhost:3000/api/live/runs/run?after=0",
    );
    act(() => {
      FakeSocket.last.end(1006);
      vi.advanceTimersByTime(500);
    });
    expect(screen.getByRole("status").textContent).toContain("is lost");
    expect(FakeSocket.last.url).toBe(
      "ws://localhost:3000/api/live/runs/run?after=5",
    );
    act(() => {
      FakeSocket.last.onopen?.();
      FakeSocket.last.send(requested(6));
    });
    expect(shown()).toHaveLength(3);
    expect(screen.queryByRole("status")).toBeNull();
  } finally {
    vi.useRealTimers();
  }
});

test("a run that the server does not know is said to be unknown", () => {
  show();
  act(() => {
    FakeSocket.last.end(4404);
  });
  expect(screen.getByRole("alert").textContent).toContain("knows no run");
});
