import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Agent, Event } from "../api/types";
import { App } from "../App";
import { FakeServer, aRun, anAgent, join, settle } from "../live/fakeServer";
import { FakeSocket } from "../live/fakeSocket";
import { ContextUsed } from "./ContextUsed";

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

async function open(...sent: (Event | Agent)[]) {
  window.location.hash = "#/runs/one";
  render(<App />);
  await join();
  follow(anAgent("a", null), ...sent);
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

function page() {
  return within(screen.getByRole("main"));
}

function at(position: number, agent = "a") {
  return {
    position,
    contract: 6 as const,
    id: `event-${String(position)}`,
    run_id: "one",
    agent_id: agent,
    turn: 1,
    seq: position,
    time: "2026-01-02T03:04:05Z",
  };
}

function text(value: string) {
  return { text: value, cut: false };
}

function started(position = 1): Event {
  return {
    ...at(position),
    kind: "agent_started",
    data: {
      agent: "reader",
      model: "default",
      task: text("Read it."),
      record: null,
      from_memory: null,
      attachments: null,
    },
  };
}

type Purpose = "points" | "summary" | "shorter_summary";

function asked(position: number, request: number, purpose: Purpose | null = null): Event {
  return { ...at(position), kind: "model_requested", data: { request, purpose } };
}

function answered(position: number, said: string, input = 1200): Event {
  return {
    ...at(position),
    kind: "model_responded",
    data: {
      text: text(said),
      tools: [],
      tools_cut: false,
      input_tokens: input,
      output_tokens: 80,
      cache_read_tokens: 0,
      cache_write_tokens: 0,
      thinking_tokens: 0,
      context_window: 200_000,
      compacts_at: 80_000,
    },
  };
}

type Compacted = Extract<Event, { kind: "agent_compacted" }>;

function compacted(position: number, changes: Partial<Compacted["data"]> = {}): Event {
  return {
    ...at(position),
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
      ...changes,
    },
  };
}

function called(position: number, id: string, tool: string, given: object): Event {
  return {
    ...at(position),
    kind: "tool_called",
    data: { call_id: id, tool, arguments: text(JSON.stringify(given)) },
  };
}

function returned(position: number, id: string, tool: string, result: string): Event {
  return {
    ...at(position),
    kind: "tool_returned",
    by_user: null,
    data: { call_id: id, tool, succeeded: true, result: text(result) },
  };
}

/** A number as the page writes it. */
function n(number: number): string {
  return number.toLocaleString();
}

/** A search by text that keeps the spaces of the page. French groups digits with its own. */
const AS_WRITTEN = { normalizer: (text: string) => text };

function mark() {
  const found = page().getByText(/compacted its history/).closest("details");
  if (found === null) throw new Error("There is no mark.");
  return found;
}

function factsOf(part: HTMLElement): string[] {
  return [...part.querySelectorAll("dt")].map(
    (name) => `${name.textContent}: ${name.nextElementSibling?.textContent ?? ""}`,
  );
}

test("a mark stands across the timeline, between what the agent saw and what it sees", async () => {
  await open(started(), asked(2, 1), answered(3, "I read two files."), compacted(4));
  expect(mark().className).toBe("historymark");
  expect(mark().open).toBe(false);
  expect(mark().querySelector("summary")?.textContent).toContain(
    `The agent compacted its history by itself, at its size limit from ${n(80_500)} tokens, `,
  );
  // What came before stays on the page, in a card of its own above the mark.
  const cards = [...document.querySelectorAll(".card.timeline")];
  expect(cards).toHaveLength(1);
  expect(cards[0]?.textContent).toContain("I read two files.");
  expect(
    cards[0]?.compareDocumentPosition(mark()) ?? 0 & Node.DOCUMENT_POSITION_FOLLOWING,
  ).toBeTruthy();
  expect(factsOf(mark())).toEqual([
    `Before: ${n(80_500)} tokens`,
    "After: The next answer says it.",
    `Cost: 2 requests, ${n(161_000)} tokens in, 900 out` +
      `${n(160_000)} of the tokens in came from the cache.`,
  ]);
  expect(within(mark()).getByText(/reached the size at which the history/)).toBeTruthy();
  expect(within(mark()).getByText("Two of three files are read.")).toBeTruthy();
  expect(
    within(mark()).getByText("Its instructions and its task, word for word"),
  ).toBeTruthy();

  // The next answer of the work says how large the context is now.
  follow(asked(5, 2), answered(6, "Now the third file.", 21_300));
  expect(mark().querySelector("summary")?.textContent).toContain(
    `at its size limit from ${n(80_500)} to ${n(21_300)} tokens, `,
  );
  expect(factsOf(mark())[1]).toBe(`After: ${n(21_300)} tokens`);
  expect(document.querySelectorAll(".card.timeline")).toHaveLength(2);

  // A mark says what the agent still sees. So it stands under every filter.
  fireEvent.click(page().getByRole("button", { name: "Tools" }));
  expect(page().getByText("No entry fits.")).toBeTruthy();
  expect(mark()).toBeTruthy();
});

test.each([
  ["limit", "The agent compacted its history by itself, at its size limit"],
  ["person", "The agent compacted its history, as a person asked"],
  ["too_large", "The agent compacted its history by itself, after a request was too large"],
  // A later worker can name a cause that the page does not know.
  ["another", "The agent compacted its history"],
])("the closed mark says what began a compaction: %s", async (cause, title) => {
  await open(started(), compacted(4, { asked_by: cause as Compacted["data"]["asked_by"] }));
  expect(mark().open).toBe(false);
  expect(mark().querySelector("summary b")?.textContent).toBe(title);
});

const STAYS = "What stands above is still here, but the agent does not see it any more.";

test.each([
  [null, STAYS],
  [
    "The prices.",
    `${STAYS}A person said what to keep. That held for this summary:The prices.`,
  ],
])("a mark of an unknown cause says nothing of a cause inside, with %s", async (keep, why) => {
  const cause = "another" as Compacted["data"]["asked_by"];
  await open(started(), compacted(4, { asked_by: cause, keep }));
  expect(mark().querySelector(".inmark")?.firstElementChild?.textContent).toBe(why);
});

test("a mark says who asked for it and what stays word for word", async () => {
  await open(
    started(),
    {
      ...at(2),
      kind: "message_taken",
      by_user: null,
      data: { id: "11111111-1111-4111-8111-111111111111", text: text("Holidays count too.") },
    },
    called(3, "q1", "ask_above", { question: "Which year?" }),
    returned(4, "q1", "ask_above", "2027."),
    compacted(5, {
      asked_by: "person",
      keep: "Keep the prices.",
      messages: ["11111111-1111-4111-8111-111111111111"],
      answers: ["q1"],
      points: [7],
      skills: ["word-document"],
    }),
  );
  const inside = within(mark());
  expect(inside.getByText(/A person asked for it and said what to keep/)).toBeTruthy();
  expect(inside.getByText("Keep the prices.").className).toBe("quoted");
  const kept = inside
    .getByText(
      "Its instructions, its task and 1 message of a person and 1 answer from the level" +
        " above, word for word",
    )
    .closest("details");
  expect(kept?.textContent).toContain("Holidays count too.");
  expect(kept?.textContent).toContain("Which year?");
  expect(kept?.textContent).toContain("2027.");
  expect(inside.getByText("1 point of its memory")).toBeTruthy();
  expect(inside.getByText(/It had loaded the skill word-document/)).toBeTruthy();
});

test("a later mark names the words of an earlier wish as such", async () => {
  await open(
    started(),
    compacted(2, { asked_by: "person", keep: "Keep the prices." }),
    compacted(3, { asked_by: "limit", keep: "Keep the prices." }),
    compacted(4, { asked_by: "too_large", keep: "Keep the prices." }),
    // A wish without words took the old ones away.
    compacted(5, { asked_by: "limit", keep: null }),
  );
  const marks = page()
    .getAllByText(/compacted its history/)
    .map((title) => title.closest("details"));
  const said = marks.map((one) => one?.textContent ?? "");
  expect(said[0]).toContain("A person asked for it and said what to keep");
  expect(said[0]).not.toContain("at an earlier compaction");
  for (const later of [marks[1], marks[2]]) {
    expect(later?.textContent).toContain(
      "A person said at an earlier compaction what to keep. That held for this summary too:",
    );
    expect(later?.querySelector(".quoted")?.textContent).toBe("Keep the prices.");
  }
  expect(said[3]).not.toContain("what to keep");
  expect(marks[3]?.querySelector(".quoted")).toBeNull();
});

test("a mark names the results that were too large for the summary", async () => {
  await open(
    started(),
    called(2, "c1", "read_file", { path: "all.csv" }),
    returned(3, "c1", "read_file", "many rows"),
    compacted(4, { asked_by: "too_large", left_out: ["c1", "c9"] }),
  );
  const inside = within(mark());
  expect(inside.getByText(/The provider refused a request as too large/).textContent).toContain(
    "the summary was written without them",
  );
  // A call that the page does not hold stands there by its id.
  const calls = [...mark().querySelectorAll(".without code")].map((one) => one.textContent);
  expect(calls).toEqual(["read_file", "c9"]);
});

// Only a request that was too large leaves results out today. The page lists what a mark
// names, whatever began the compaction.
test.each(["person", "limit", "another"])(
  "a mark of the cause %s names results that were left out",
  async (cause) => {
    const asked = cause as Compacted["data"]["asked_by"];
    await open(
      started(),
      called(2, "c1", "read_file", { path: "all.csv" }),
      returned(3, "c1", "read_file", "many rows"),
      compacted(4, { asked_by: asked, left_out: ["c1"] }),
    );
    const said = "The summary was written without these results.";
    expect(within(mark()).getByText(said, { exact: false })).toBeTruthy();
    const calls = [...mark().querySelectorAll(".without code")].map((one) => one.textContent);
    expect(calls).toEqual(["read_file"]);
  },
);

function entries(): string[] {
  return [...document.querySelectorAll(".event")].map((one) => {
    const said = [...one.querySelectorAll("strong, p")].map((part) => part.textContent);
    return said.join(" | ");
  });
}

test("the requests of a compaction say what they are for", async () => {
  await open(
    started(),
    asked(2, 1, "points"),
    answered(3, "Nothing to mark."),
    asked(4, 2, "summary"),
    answered(5, "A summary that is far too long."),
    asked(6, 3, "shorter_summary"),
    answered(7, "Two of three files are read."),
    compacted(8),
  );
  const tokens = `Tokens: ${n(1200)} in, 80 out`;
  expect(entries().slice(1)).toEqual([
    "Request 1 to the model, to compact the history | First the agent marks in its memory" +
      " what later work needs.",
    `The model answered | Nothing to mark. | ${tokens}`,
    "Request 2 to the model, to compact the history | The agent writes the summary with" +
      " which it goes on.",
    // A summary that no mark took stays readable.
    `The model wrote the summary | A summary that is far too long. | ${tokens}`,
    "Request 3 to the model, to compact the history | The summary was too long. The agent" +
      " writes a shorter one.",
    // The mark holds this one. The page does not show it twice.
    `The model wrote the summary | It stands in the mark below. | ${tokens}`,
  ]);
  // The size behind the mark comes from the work, not from the compaction itself.
  expect(mark().querySelector("summary")?.textContent).toContain(
    `from ${n(80_500)} tokens,`,
  );
});

test("a compaction that failed or never came says so in the timeline", async () => {
  await open(
    started(),
    {
      ...at(2),
      kind: "compaction_failed",
      data: { reason: text("No summary came."), asked_by: "person", next_at: 88_000 },
    },
    { ...at(3), kind: "compaction_not_done", data: { keep: "The prices." } },
  );
  expect(entries().slice(1)).toEqual([
    "The history of the agent could not be compacted | The agent goes on with its whole" +
      ` history. A person had asked for it. It is tried again at ${n(88_000)} tokens.`,
    "The agent ended before its history was compacted | A person had asked for it and had" +
      " said what to keep. | The prices.",
  ]);
  expect(page().getByText("No summary came.")).toBeTruthy();
  // Both are messages of the system to whoever reads the run.
  fireEvent.click(page().getByRole("button", { name: "Messages" }));
  expect(entries()).toHaveLength(3);
});

function card() {
  return within(page().getByRole("region", { name: "The agent 1 reader" }));
}

const SIZES = { context_tokens: 60_000, context_window: 200_000, compacts_at: 80_000 };

test("the card of an agent shows its context up to the next compaction", async () => {
  await open(started());
  follow(anAgent("a", null, { ...SIZES, compaction_wish: null }));
  const meter = card().getByRole("meter", { name: "Used of the context" });
  expect(meter.getAttribute("aria-valuenow")).toBe("60000");
  expect(meter.getAttribute("aria-valuemax")).toBe("80000");
  // Nothing is wrong when the bar is full. The history is compacted then.
  expect(meter.className).toBe("meter");
  expect(card().getByText(`${n(60_000)} of ${n(80_000)} tokens`, AS_WRITTEN)).toBeTruthy();
  expect(
    card().getByText(
      `At ${n(80_000)} tokens its history is compacted. The model could take ${n(200_000)}.`,
      AS_WRITTEN,
    ),
  ).toBeTruthy();
  expect(card().queryByText("Compacted")).toBeNull();

  // While it compacts the card says so, and its marks lead into the timeline.
  follow(asked(2, 1, "summary"));
  expect(card().getByText("compacts its history")).toBeTruthy();
  follow(answered(3, "Two files."), compacted(4));
  expect(card().getByText("is working")).toBeTruthy();
  const seen = vi.fn();
  (mark().parentElement as HTMLElement).scrollIntoView = seen;
  const marks = card().getByText("Compacted").nextElementSibling as HTMLElement;
  expect(marks.textContent).toMatch(/^once, at .+ by itself, at its size limit$/);
  fireEvent.click(within(marks).getByRole("button"));
  expect(seen).toHaveBeenCalledOnce();
  expect(document.activeElement).toBe(mark().querySelector("summary"));

  // Each of two marks has a line with its cause.
  follow(compacted(7, { asked_by: "person" }));
  expect(marks.textContent).toMatch(/^2 times:/);
  const lines = within(marks).getAllByRole("listitem");
  expect(lines[0]?.textContent).toMatch(/^at .+ by itself, at its size limit$/);
  expect(lines[1]?.textContent).toMatch(/^at .+, as a person asked$/);
});

test("an agent that is never compacted has its context in words", async () => {
  await open(started());
  follow(anAgent("a", null, { context_tokens: 500, context_window: 2_000, compacts_at: null }));
  expect(card().queryByRole("meter")).toBeNull();
  const quarter = (0.25).toLocaleString(undefined, { style: "percent" });
  const words = new RegExp(`^500 of .* tokens, ${quarter}$`);
  expect(card().getByText(words, AS_WRITTEN)).toBeTruthy();
});

test("the progress of a run has the bar in its line", () => {
  render(<ContextUsed agent={anAgent("a", null, SIZES)} inLine />);
  expect(screen.getByRole("meter").getAttribute("aria-valuemax")).toBe("80000");
  const line = `${n(60_000)} of ${n(80_000)} tokens until its history is compacted`;
  expect(screen.getByText(line, AS_WRITTEN)).toBeTruthy();
  expect(screen.queryByText(/The model could take/)).toBeNull();
});

const WISH = "/api/agents/a/compaction";

test("a person asks an agent to compact its history and says what to keep", async () => {
  await open(started());
  // A server of an earlier version compacts nothing, so the page offers nothing.
  expect(card().queryByRole("button", { name: /Compact/ })).toBeNull();
  follow(anAgent("a", null, { ...SIZES, compaction_wish: null }));
  fireEvent.click(card().getByRole("button", { name: "Compact the history of 1 reader now" }));
  const form = within(card().getByRole("form", { name: "Compact the history of 1 reader" }));
  expect(form.getByText(/It happens before the next request to the model/)).toBeTruthy();
  const field = form.getByLabelText("What to keep");
  expect(field.getAttribute("maxlength")).toBe("1000");
  fireEvent.change(field, { target: { value: " Keep the prices. " } });
  fireEvent.click(form.getByRole("button", { name: "Compact" }));
  await settle();
  expect(server.sent).toEqual([
    { method: "POST", path: WISH, body: { keep: "Keep the prices." } },
  ]);
  expect(card().queryByRole("form")).toBeNull();

  // The agent says that the wish waits. It can be taken back until the agent begins.
  const wish = { keep: "Keep the prices.", time: "2026-01-02T03:04:05Z", begun: false, by_user: null };
  follow(anAgent("a", null, { ...SIZES, compaction_wish: wish }));
  const waits = within(card().getByRole("status"));
  expect(waits.getByText(/You asked for a compaction/).textContent).toContain(
    "It happens before the next request to the model.",
  );
  expect(waits.getByText("Keep the prices.").className).toBe("quoted");
  fireEvent.click(waits.getByRole("button", { name: "Take it back" }));
  await settle();
  expect(server.sent[1]).toEqual({ method: "DELETE", path: WISH, body: undefined });

  // Once the agent has begun, nobody takes the wish back. The wish says so first.
  follow(anAgent("a", null, { ...SIZES, compaction_wish: { ...wish, begun: true } }));
  expect(card().getByText(/The agent is at it/)).toBeTruthy();
  expect(card().queryByRole("button", { name: "Take it back" })).toBeNull();
  follow(asked(2, 1, "points"));
  expect(card().getByText(/The agent is at it/)).toBeTruthy();
  expect(card().queryByRole("button", { name: "Take it back" })).toBeNull();
});

test("a wish without words asks for nothing to keep, and a refusal shows", async () => {
  await open(started());
  follow(anAgent("a", null, { state: "waiting", compaction_wish: null }));
  fireEvent.click(card().getByRole("button", { name: /Compact the history/ }));
  expect(card().getByText(/It is not woken, and compacts when it goes on/)).toBeTruthy();
  const refused = "The agent did nothing since its beginning.";
  server.answers.set(WISH, { status: 409, body: { detail: refused } });
  fireEvent.click(card().getByRole("button", { name: "Compact" }));
  await settle();
  expect(server.sent).toEqual([{ method: "POST", path: WISH, body: { keep: null } }]);
  expect(card().getByRole("alert").textContent).toBe(refused);
  // The form stays, so nothing that was written is lost.
  expect(card().getByRole("form")).toBeTruthy();

  // An agent at its end takes no wish.
  follow(anAgent("a", null, { state: "finished", compaction_wish: null }));
  expect(card().queryByRole("button", { name: /Compact/ })).toBeNull();
});
