import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { App } from "../App";
import type {
  Event,
  Notice,
  Project,
  ResultOfThread,
  RunOfThread,
  Thread,
  ThreadInPage,
} from "../api/types";
import {
  FakeServer,
  Refusal,
  aFile,
  aHeldLine,
  aMissingResult,
  aPoint,
  aPointQuestion,
  aProject,
  aQuestion,
  aRunOf,
  aThread,
  aThreadInPage,
  aThreadPage,
  anAgent,
  join,
  settle,
  tell,
} from "../live/fakeServer";
import { FakeSocket } from "../live/fakeSocket";
import { aNote } from "./fakeEntries";
import { whoHas, whoLets } from "./whoHas";

const CONSOLE = {
  title: "Console",
  kind: "console",
  opened_by: "server",
} as const;
const CARS = aThread("cars", { title: "Count cars", opened_by: "coordinator" });
const LINE = "/api/threads/talk/runs";

/** A stand-in for what tells the page that a part of it grew. */
class Growth {
  static all: Growth[] = [];
  readonly grew: () => void;

  constructor(grew: () => void) {
    this.grew = grew;
    Growth.all.push(this);
  }

  observe() {
    this.grew();
  }

  disconnect() {
    Growth.all = Growth.all.filter((one) => one !== this);
  }
}

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
  Growth.all = [];
  vi.stubGlobal("ResizeObserver", Growth);
  server.gives.set("/api/projects/parking", aProject("parking"));
  giveAtWork({});
  server.gives.set("/api/waiting?project=parking", []);
  server.gives.set("/api/waiting/lines?project=parking", []);
  server.gives.set("/api/projects/parking/notes", []);
  give([]);
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

function give(
  runs: RunOfThread[],
  console: Partial<Thread> = {},
  ...work: Thread[]
) {
  const talk = aThread("talk", { ...CONSOLE, ...console });
  server.gives.set("/api/projects/parking/threads", [...work, talk]);
  server.gives.set("/api/threads/talk", talk);
  server.gives.set(LINE, runs);
}

/** The threads that the filters of the server find, each list whole. */
interface AtWork {
  waiting?: ThreadInPage[];
  working?: ThreadInPage[];
  open?: ThreadInPage[];
}

function giveAtWork(found: AtWork, closed = 0) {
  for (const state of ["waiting", "working", "open"] as const) {
    const page = aThreadPage(found[state] ?? []);
    const counts = { ...page.by_state, open: found.open?.length ?? 0, closed };
    server.gives.set(
      `/api/projects/parking/threads/page?state=${state}`,
      { ...page, by_state: counts },
    );
  }
}

async function open(address = "#/consoles/parking") {
  window.location.hash = address;
  render(<App />);
  await join();
}

function page() {
  return within(screen.getByRole("main"));
}

function turn(place: number) {
  return within(page().getByRole("article", { name: `Run ${String(place)}` }));
}

function field(label: string) {
  return page().getByLabelText<HTMLTextAreaElement>(label);
}

function fill(label: string, value: string) {
  fireEvent.change(field(label), { target: { value } });
}

async function press(name: string) {
  fireEvent.click(page().getByRole("button", { name }));
  await settle();
}

function aNotice(changes: Partial<Notice> = {}): Notice {
  return {
    files: [],
    thread_id: "cars",
    thread: "Count cars",
    opened_by: "coordinator",
    run_id: "cars-1",
    reason: "finished",
    text: "There are nine cars.",
    wakes: true,
    time: "2026-01-02T03:04:05Z",
    ...changes,
  };
}

/** The events of one call and of its result, two for each call. */
function calls(
  ...made: [
    tool: string,
    given: object | string,
    result: string,
    fails?: boolean,
  ][]
): Event[] {
  return made.flatMap(([tool, given, result, fails = false], index) => {
    const text = typeof given === "string" ? given : JSON.stringify(given);
    const both = { call_id: String(index), tool };
    const frame = { agent_id: "agent", run_id: "talk-1" };
    return [
      {
        ...frame,
        position: 2 * index + 1,
        turn: 1,
        kind: "tool_called",
        data: { ...both, arguments: { text, cut: false } },
      },
      {
        ...frame,
        position: 2 * index + 2,
        // An answer of a person comes in a later turn.
        turn: 2,
        kind: "tool_returned",
        data: {
          ...both,
          succeeded: !fails,
          result: { text: result, cut: false },
        },
      },
    ] as unknown as Event[];
  });
}

test("the talk shows who said something and what the coordinator answered", async () => {
  give([
    aRunOf("talk", 1, {
      state: "finished",
      task: "Count.",
      answer: "I opened one.",
    }),
    aRunOf("talk", 2, {
      state: "finished",
      entered_by: "server",
      notices: [
        aNotice(),
        aNotice({
          thread: "Fees",
          thread_id: "fees",
          reason: "stopped",
          text: "",
        }),
      ],
    }),
  ]);
  await open();
  expect(page().getByText("Count.").textContent).toContain("You, ");
  expect(turn(1).getByText("I opened one.")).toBeTruthy();
  // What the server says is no text of a person.
  const told = turn(2).getByRole("list", { name: "From the server" });
  expect(turn(2).queryByText(/^You/)).toBeNull();
  const [cars, fees] = within(told).getAllByRole("listitem");
  expect(cars?.textContent).toContain("finishedCount cars");
  expect(cars?.textContent).toContain("There are nine cars.");
  const links = [...(cars?.querySelectorAll("a") ?? [])];
  expect(links.map((link) => [link.textContent, link.getAttribute("href")])).toEqual([
    ["Count cars", "#/threads/cars"],
    ["its run", "#/runs/cars-1"],
  ]);
  // Each of them has the look of a link.
  expect(links.every((link) => link.className === "link")).toBe(true);
  expect(fees?.textContent).toContain("stoppedFees");
  expect(fees?.querySelector("details")).toBeNull();
});

test("a long message to the coordinator shows its first lines and opens in place", async () => {
  const message = Array.from({ length: 12 }, (_, at) => `Goal ${String(at + 1)}`).join("\n");
  give([
    aRunOf("talk", 1, { state: "finished", task: "Count the cars." }),
    aRunOf("talk", 2, { state: "finished", task: message }),
  ]);
  await open();
  expect(turn(1).getByText("Count the cars.")).toBeTruthy();
  expect(turn(1).queryByRole("group")).toBeNull();
  const whole = turn(2).getByRole<HTMLDetailsElement>("group");
  expect(whole.open).toBe(false);
  expect(whole.querySelector("summary")?.textContent).toBe("The whole message, 12 lines");
  expect(whole.querySelector(".folded")?.textContent).toBe(message);
});

test("a notice says what its text is", async () => {
  const reasons = ["finished", "asks", "stayed_out", "not_requested", "closed"] as const;
  const notices = reasons.map((reason) => aNotice({ reason, text: `text of ${reason}` }));
  give([aRunOf("talk", 1, { state: "finished", entered_by: "server", notices })]);
  await open();
  const told = turn(1).getByRole("list", { name: "From the server" });
  const items = within(told).getAllByRole("listitem");
  expect(
    items.map((item) => [
      item.querySelector(".chip")?.textContent,
      item.querySelector("summary")?.textContent,
    ]),
  ).toEqual([
    ["finished", "Result"],
    ["asks", "Question"],
    ["not brought in", "Why"],
    // A request can be there already, so the word does not say that there is none.
    ["request", "Why"],
    ["closed", "Result"],
  ]);
});

test("the summary of a run can be opened, and a missing one changes nothing", async () => {
  const summary = "The person wants to know the cars.";
  give([
    aRunOf("talk", 1, { state: "finished", answer: "I look.", summary }),
    aRunOf("talk", 2, { state: "finished", answer: "Nine.", summary: null }),
  ]);
  await open();
  expect(turn(1).getByText(summary).closest("details")).toBeTruthy();
  expect(turn(2).queryByText(/later runs know/)).toBeNull();
});

test("a fold is a mark across the talk with the summary of the conversation", async () => {
  const fold = {
    entered_by: "server",
    folds_to: 2,
    task: "Fold them.",
  } as const;
  const conversation = "The person wants to know the **cars**.";
  give([
    aRunOf("talk", 3, {
      ...fold,
      state: "finished",
      conversation,
      answer: "Written.",
    }),
    // What a run wrote that then failed does not count.
    aRunOf("talk", 4, { ...fold, state: "failed", conversation }),
    aRunOf("talk", 5, { ...fold, state: "running" }),
    aRunOf("talk", 6, { ...fold, entered_by: "person", state: "running" }),
  ]);
  await open();
  const title = "The coordinator summed up the runs up to 2 by itself";
  const mark = turn(3).getByText(title).closest("details");
  expect(mark?.className).toBe("historymark");
  expect(mark?.open).toBe(false);
  // A model writes a summary with marks for the form, as it writes an answer.
  expect(turn(3).getByText("cars").tagName).toBe("STRONG");
  expect(turn(3).getByText("cars").closest("details")).toBe(mark);
  expect(turn(3).getByRole("link", { name: "Run 3" }).getAttribute("href")).toBe("#/runs/talk-3");
  expect(
    turn(4).getByText(/^It did not sum up the runs up to 2\./),
  ).toBeTruthy();
  expect(turn(4).queryByText("cars")).toBeNull();
  expect(
    turn(5).getByText("The coordinator sums up the runs up to 2 by itself."),
  ).toBeTruthy();
  // Where a person asked for it, a line of its own says so.
  expect(turn(6).getByText("The coordinator sums up the runs up to 2.")).toBeTruthy();
  expect(turn(6).getByText(/A person asked for it/)).toBeTruthy();
  for (const place of [3, 4, 5]) {
    expect(turn(place).queryByText(/Fold them|Written/)).toBeNull();
  }
});

test("the page stays at its end until a person scrolls up", async () => {
  await open();
  const main = screen.getByRole("log", { name: "The talk with the coordinator" });
  const size = vi.spyOn(main, "scrollHeight", "get");
  function grow(height: number) {
    size.mockReturnValue(height);
    for (const one of Growth.all) one.grew();
    return main.scrollTop;
  }
  expect(grow(500)).toBe(500);
  expect(grow(900)).toBe(900);
  main.scrollTop = 200;
  fireEvent.scroll(main);
  expect(grow(1200)).toBe(200);
  cleanup();
  expect(Growth.all).toEqual([]);
});

test("a turn shows what the coordinator did", async () => {
  give([aRunOf("talk", 1, { state: "finished" })], {}, CARS);
  server.gives.set(
    "/api/runs/talk-1/events?limit=1000",
    calls(
      ["list_threads", {}, "None."],
      [
        "open_thread",
        { title: "Count cars", task: "Count the cars." },
        "It is open.",
      ],
      [
        "message_thread",
        { thread: "cars", text: "Use euros." },
        "Nobody.",
        true,
      ],
      ["write_note", { name: "goals", text: "Count." }, "Written."],
      [
        "ask_above",
        { question: "Is it right?", tried: "All." },
        "Send it back.",
      ],
      ["add_task", '{"thread": "ca', "Entered."],
    ),
  );
  await open();
  const acts = within(
    turn(1).getByRole("list", { name: "What the coordinator did" }),
  );
  const [opened, message, note, asked, cut] = acts.getAllByRole("listitem");
  expect(acts.getAllByRole("listitem")).toHaveLength(5);
  expect(opened?.textContent).toBe(
    "openedCount carsWhat it wroteCount the cars.",
  );
  expect(opened?.querySelector("a")?.getAttribute("href")).toBe(
    "#/threads/cars",
  );
  expect(message?.textContent).toContain("not done: messageCount carsNobody.");
  expect(note?.textContent).toContain("notegoals");
  expect(asked?.textContent).toBe(
    "asked youWhat it wroteIs it right?Send it back.",
  );
  // The arguments were cut off.
  expect(cut?.textContent).toBe("task");
});

test("a turn does not say that a thread was closed whose result a person confirms", async () => {
  give([aRunOf("talk", 1, { state: "finished" })], {}, CARS);
  const waits =
    "In this project a person confirms every result. So the thread stays open, and its" +
    " result waits for a person now, on the page of the thread.";
  server.gives.set(
    "/api/runs/talk-1/events?limit=1000",
    calls(
      ["close_thread", { thread: "cars", take_result: true }, waits],
      ["close_thread", { thread: "cars", take_result: false }, "The thread is closed."],
    ),
  );
  await open();
  const acts = within(turn(1).getByRole("list", { name: "What the coordinator did" }));
  expect(acts.getAllByRole("listitem").map((one) => one.textContent)).toEqual([
    "checkedCount cars",
    "closedCount cars",
  ]);
});

/** Open the line of a turn that says what became of points, and return what it holds. */
async function openPoints(place: number, name: string) {
  const line = turn(place).getByText(name).closest("details");
  if (line === null) throw new Error("The line does not open.");
  line.open = true;
  fireEvent(line, new Event("toggle"));
  await settle();
  const list = within(line).getByRole("list", { name: "What became of the points" });
  return { line, points: within(list).getAllByRole("listitem") };
}

test("a turn counts what became of the points, and shows each when a person asks", async () => {
  give([aRunOf("talk", 1, { state: "finished" })]);
  server.gives.set(
    "/api/runs/talk-1/events?limit=1000",
    calls(
      ["take_in_point", { point: 12, reason: "It holds for all." }, "Point 12 is in it."],
      ["leave_points", { points: [13, 14], reason: "Known." }, "They are left out."],
      ["ask_about_point", { point: 15, question: "Is it so?" }, "A person decides."],
      ["mark_point", { kind: "fact", text: "It has a gate." }, "Point 30 is marked."],
      ["mark_out_of_date", { point: 9 }, "In this project a person decides.", true],
    ),
  );
  const ofProject = { level: "project", project_id: "parking" } as const;
  for (const number of [12, 13, 14, 15]) {
    server.gives.set(`/api/points/${String(number)}`, aPoint(number, ofProject));
  }
  server.gives.set("/api/runs/talk-1/points", [
    aPoint(30, { project_id: "parking", taken_in_as: 31, above: "handed_on" }),
  ]);
  await open();
  const line = "5 points: 1 taken into the memory, 1 of its own, 2 left out, 1 asked you";
  // Nothing is loaded for a line that stays closed.
  expect(turn(1).getByText(line)).toBeTruthy();
  expect(server.asked.filter((path) => /points\/\d|talk-1\/points/.test(path))).toEqual([]);

  const { line: opened, points } = await openPoints(1, line);
  expect(points.map((one) => one.textContent)).toEqual([
    "taken inFactpoint 12 (entry 12)It holds for all.",
    "left outFactpoint 13 (entry 13)Known.",
    "left outFactpoint 14 (entry 14)Known.",
    "asked youFactpoint 15 (entry 15)Is it so?",
    "its ownFactIt has a gate. (entry 31)",
  ]);
  expect(points.map((one) => one.querySelector("a")?.getAttribute("href"))).toEqual(
    [12, 13, 14, 15, 31].map((number) => `#/projects/parking/memory/${String(number)}`),
  );
  expect(within(opened).getByText(/You can change each of these decisions/)).toBeTruthy();
});

test("a point that the coordinator marks has no entry before the project gets it", async () => {
  server.gives.set("/api/projects/parking", aProject("parking", { archived_at: "2026-01-03" }));
  give([aRunOf("talk", 1, { state: "finished" })]);
  server.gives.set(
    "/api/runs/talk-1/events?limit=1000",
    calls(["mark_point", { kind: "fact", text: "It has a gate." }, "Point 30 is marked."]),
  );
  server.gives.set("/api/runs/talk-1/points", [aPoint(30, { project_id: "parking" })]);
  await open();
  const { line, points } = await openPoints(1, "1 point: of its own");
  expect(points.map((one) => one.textContent)).toEqual(["its ownFactIt has a gate. "]);
  // A project in the archive takes no change.
  expect(within(line).queryByText(/You can change/)).toBeNull();
});
test("the closed mark of a fold says who began it", async () => {
  const fold = { state: "finished", conversation: "Two things." } as const;
  const asked = { ...fold, entered_by: "person" } as const;
  give([
    aRunOf("talk", 1, { ...fold, entered_by: "server", folds_to: 4 }),
    aRunOf("talk", 2, { ...asked, entered_by_user: { id: "reader", name: "Reader" }, folds_to: 7 }),
    aRunOf("talk", 3, { ...asked, entered_by_user: { id: "anna", name: "Anna" }, folds_to: 8 }),
  ]);
  await open();
  const said = [1, 2, 3].map((place) => {
    const title = turn(place).getByText(/^The coordinator summed up/);
    expect(title.closest("details")?.open).toBe(false);
    return title.textContent;
  });
  expect(said).toEqual([
    "The coordinator summed up the runs up to 4 by itself",
    "The coordinator summed up the runs up to 7, as you asked",
    "The coordinator summed up the runs up to 8, as Anna asked",
  ]);
});

const FOLD = "/api/projects/parking/console/fold";

test("a person has the talk of a console at rest summed up", async () => {
  const done = { state: "finished", answer: "Done.", keep: null } as const;
  const works = { ...done, state: "running" } as const;
  give([aRunOf("talk", 1, done), aRunOf("talk", 2, works)] as RunOfThread[]);
  await open();
  const ask = "Compact the talk with the coordinator now";
  // While a run works there is an agent, and the page of the run has the way.
  expect(page().queryByRole("button", { name: ask })).toBeNull();
  give([aRunOf("talk", 1, done), aRunOf("talk", 2, done)] as RunOfThread[]);
  await tell({ what: "thread", thread_id: "talk" });
  const rest = "The coordinator is at rest.";
  expect(page().getByText(`${rest} Runs 1 to 2 are not summed up yet.`)).toBeTruthy();
  await press(ask);
  const label = { name: "Compact the talk with the coordinator" };
  const form = within(page().getByRole("form", label));
  expect(form.getByText(/The coordinator does it in a run of its own, at once/)).toBeTruthy();

  // The server knows more than the page. What it says stands in the form.
  const refused = "A run of the console is not at its end.";
  server.answers.set(FOLD, { status: 409, body: { detail: refused } });
  fireEvent.click(form.getByRole("button", { name: "Compact" }));
  await settle();
  expect(form.getByRole("alert").textContent).toBe(refused);
  server.answers.set(FOLD, { status: 201, body: aRunOf("talk", 3) });
  fireEvent.change(form.getByLabelText("What to keep"), { target: { value: "The prices." } });
  fireEvent.click(form.getByRole("button", { name: "Compact" }));
  await settle();
  expect(server.sent.map((one) => one.body)).toEqual([{ keep: null }, { keep: "The prices." }]);
  expect(server.sent[1]?.path).toBe(FOLD);
  expect(page().queryByRole("form", { name: /Compact/ })).toBeNull();

  // The fold says who asked for it and with which words. Nothing is left to sum up then.
  const fold = { ...done, entered_by: "person", folds_to: 2, keep: "The prices." } as const;
  const runs = [aRunOf("talk", 1, done), aRunOf("talk", 2, done)];
  give([...runs, aRunOf("talk", 3, { ...fold, conversation: "Two things." })] as RunOfThread[]);
  await tell({ what: "thread", thread_id: "talk" });
  const title = "The coordinator summed up the runs up to 2, as a person asked";
  expect(turn(3).getByText(title).tagName).toBe("B");
  expect(turn(3).getByText(/A person asked for it and said what to keep/)).toBeTruthy();
  expect(turn(3).getByText("The prices.").className).toBe("quoted");
  expect(page().queryByRole("button", { name: ask })).toBeNull();
  // A run behind the fold can be summed up again.
  give([
    ...runs,
    aRunOf("talk", 3, { ...fold, conversation: "Two things." }),
    aRunOf("talk", 4, done),
  ] as RunOfThread[]);
  await tell({ what: "thread", thread_id: "talk" });
  expect(page().getByRole("button", { name: ask })).toBeTruthy();
  expect(page().getByText(`${rest} Run 4 is not summed up yet.`)).toBeTruthy();
});

test("behind a fold of the server the page names the runs that are left", async () => {
  const done = { state: "finished", answer: "Done.", keep: null } as const;
  const fold = { ...done, entered_by: "server", folds_to: 4, conversation: "Cars." } as const;
  const runs = [1, 2, 3, 4, 5, 6, 7].map((place) => aRunOf("talk", place, done));
  // The server folds up to a place and leaves the newest runs as they are.
  give([...runs, aRunOf("talk", 8, fold)] as RunOfThread[]);
  await open();
  const line = "The coordinator is at rest. Runs 5 to 7 are not summed up yet.";
  expect(page().getByText(line)).toBeTruthy();
});

test("a run that was stopped before its agent began is nothing to sum up", async () => {
  const done = { state: "finished", answer: "Done.", keep: null, began: true } as const;
  const fold = { ...done, entered_by: "server", folds_to: 1, conversation: "Cars." } as const;
  const stopped = { state: "stopped", keep: null, began: false } as const;
  const runs = [aRunOf("talk", 1, done), aRunOf("talk", 2, fold), aRunOf("talk", 3, stopped)];
  give(runs);
  await open();
  const ask = { name: "Compact the talk with the coordinator now" };
  expect(page().queryByRole("button", ask)).toBeNull();
  // Beside one that began, it is not named either.
  give([...runs, aRunOf("talk", 4, done)]);
  await tell({ what: "thread", thread_id: "talk" });
  const line = "The coordinator is at rest. Run 4 is not summed up yet.";
  expect(page().getByText(line)).toBeTruthy();
});

test("a console offers no fold where nobody could make one", async () => {
  const ask = { name: "Compact the talk with the coordinator now" };
  // A project in the archive takes no run.
  server.gives.set(
    "/api/projects/parking",
    aProject("parking", { archived_at: "2026-01-03T03:04:05Z" }),
  );
  const done = { state: "finished", keep: null } as const;
  give([aRunOf("talk", 1, done)] as RunOfThread[]);
  await open();
  expect(page().getByText(/The project is archived/)).toBeTruthy();
  expect(page().queryByRole("button", ask)).toBeNull();
});

test("what a fold marked is only offered, and so is that of a run that failed", async () => {
  give([
    aRunOf("talk", 1, { state: "failed" }),
    aRunOf("talk", 2, { state: "finished", entered_by: "server", folds_to: 1 }),
  ]);
  const marks = (number: number) =>
    ["mark_point", { kind: "fact", text: "It has a gate." }, `Point ${String(number)} is marked.`] as const;
  server.gives.set(
    "/api/runs/talk-1/events?limit=1000",
    calls(["leave_points", { points: [13], reason: "Known." }, "It is left out."], [...marks(29)]),
  );
  server.gives.set("/api/runs/talk-2/events?limit=1000", calls([...marks(30)], [...marks(32)]));
  server.gives.set("/api/runs/talk-2/points", [
    aPoint(30, { project_id: "parking", taken_in_as: 31, above: "handed_on" }),
  ]);
  await open();
  const { line: failed } = await openPoints(
    1,
    "2 points: 1 offered to the memory, 1 left out",
  );
  const later = "The coordinator decides in a later run on what it offered.";
  expect(failed.querySelector(".hint")?.textContent).toBe(
    `You can change each of these decisions at its entry. ${later}`,
  );
  const { line: fold, points } = await openPoints(2, "2 points: 2 offered to the memory");
  expect(points.map((one) => one.textContent)).toEqual([
    "offeredFactIt has a gate. (entry 31)",
    "offeredFactIt has a gate. ",
  ]);
  expect(fold.querySelector(".hint")?.textContent).toBe(later);
  // In such a project a person decides.
  server.gives.set("/api/projects/parking", aProject("parking", { memory: "manual" }));
  await tell({ what: "project", project_id: "parking" });
  expect(fold.querySelector(".hint")?.textContent).toBe("You decide on what it offered.");
});

/** The names on the cards of a turn, each with the thread that it names. */
function filesOf(place: number): string[] {
  const cards = turn(place).queryByRole("group", { name: `Files of run ${String(place)}` });
  return [...(cards?.querySelectorAll(".what") ?? [])].map((one) => {
    const from = one.querySelector("a")?.textContent;
    return `${one.querySelector("strong")?.textContent ?? ""}${from ? ` of ${from}` : ""}`;
  });
}

test("a turn shows the files that the coordinator saved, as they come", async () => {
  give([aRunOf("talk", 1, { state: "running" })]);
  await open();
  expect(filesOf(1)).toEqual([]);
  const plan = aFile("plan.zip", {
    ...{ version: 2, run_id: "talk-1", thread_id: "talk", thread: "Console" },
    by_coordinator: true,
  });
  server.gives.set(LINE, [aRunOf("talk", 1, { state: "running", files: [plan] })]);
  await tell({ what: "project", project_id: "parking" });
  expect(filesOf(1)).toEqual(["plan.zip"]);
  expect(turn(1).getByRole("link", { name: "Download plan.zip" }).getAttribute("href")).toBe(
    "/api/projects/parking/files/plan.zip/content?version=2",
  );
  // An attachment that it saved stands among its acts and gets no card.
  const rules = aFile("rules.md", { ...plan, name: "rules.md", belongs_to: "attachments" });
  server.gives.set(LINE, [aRunOf("talk", 1, { state: "running", files: [plan, rules] })]);
  await tell({ what: "project", project_id: "parking" });
  expect(filesOf(1)).toEqual(["plan.zip"]);
});

test("a turn shows the files of the threads that it was told of", async () => {
  const saved = (name: string, version: number, thread: string) =>
    aFile(name, { version, kind: "application/zip", run_id: "r", thread_id: thread, thread });
  const old = aNotice();
  give([
    aRunOf("talk", 1, {
      entered_by: "server",
      state: "finished",
      answer: "Both are done.",
      notices: [
        aNotice({ files: [saved("cars.zip", 1, "Cars"), saved("both.zip", 1, "Cars")] }),
        aNotice({ files: [saved("both.zip", 2, "Bicycles")] }),
      ],
    }),
    aRunOf("talk", 2, { entered_by: "server", state: "finished", notices: [old] }),
  ]);
  await open();
  expect(filesOf(1)).toEqual(["cars.zip of Cars", "both.zip of Bicycles"]);
  expect(filesOf(2)).toEqual([]);
  // The cards stand below the answer.
  const answer = turn(1).getByText("Both are done.");
  const cards = turn(1).getByRole("group", { name: "Files of run 1" });
  expect(answer.compareDocumentPosition(cards)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
});

test("a turn says what the coordinator was told along with the text of a person", async () => {
  const along = (thread: string, changes: Partial<Notice> = {}) =>
    aNotice({ thread, opened_by: "person", wakes: false, ...changes });
  const saved = aFile("cars.zip", { run_id: "r", thread_id: "cars", thread: "Cars" });
  give([
    aRunOf("talk", 1, {
      task: "How do things stand?",
      state: "finished",
      notices: [along("Cars", { files: [saved] })],
    }),
    aRunOf("talk", 2, {
      entered_by: "server",
      state: "finished",
      notices: [along("Bicycles"), along("Fees"), aNotice({ thread: "Report" })],
    }),
  ]);
  await open();
  expect(turn(1).getByText("How do things stand?")).toBeTruthy();
  expect(turn(1).queryByRole("list", { name: "From the server" })).toBeNull();
  const about = (place: number, line: string) => {
    const fold = turn(place).getByText(line).closest("details");
    if (fold === null) throw new Error("The line does not open.");
    return within(fold)
      .getAllByRole("link", { hidden: true })
      .map((one) => one.textContent)
      .filter((one) => one !== "its run");
  };
  expect(about(1, "Told with it: Cars")).toEqual(["Cars"]);
  // The thread shows its files itself.
  expect(filesOf(1)).toEqual([]);
  // What woke the coordinator stands for itself.
  const told = turn(2).getByRole("list", { name: "From the server" });
  expect(within(told).getAllByRole("link").map((one) => one.textContent)).toEqual([
    "Report",
    "its run",
  ]);
  expect(about(2, "Told with it: Fees and 1 more thread")).toEqual(["Bicycles", "Fees"]);
});

test("a coordinator at work shows its acts as they come and takes a message", async () => {
  give([aRunOf("talk", 1, { state: "running" })]);
  await open();
  const events = calls(["close_thread", { thread: "other" }, "Closed."]);
  const sockets = FakeSocket.all.filter((one) =>
    one.url.includes("/runs/talk-1"),
  );
  act(() => {
    for (const socket of sockets) {
      for (const event of events) socket.send(event);
      socket.send({
        kind: "agent_changed",
        agent: anAgent("one", null, { type: "coordinator" }),
      });
    }
  });
  expect(turn(1).getByText("closed").parentElement?.textContent).toBe(
    "closedother",
  );
  fill("Message to 1 coordinator", "The flat rate is 6 euros.");
  fireEvent.click(turn(1).getByRole("button", { name: "Send" }));
  await settle();
  expect(server.sent.map((one) => one.path)).toEqual([
    "/api/agents/one/messages",
  ]);
});

test("a message to the coordinator stays in its field when the run ends", async () => {
  const message = "The flat rate is 6 euros.";
  give([aRunOf("talk", 1, { state: "running" })]);
  await open();
  const socket = FakeSocket.ofRun("talk-1");
  const coordinator = anAgent("one", null, { type: "coordinator" });
  act(() => {
    socket.send({ kind: "agent_changed", agent: coordinator });
  });
  fill("Message to 1 coordinator", message);
  act(() => {
    socket.send({ kind: "agent_changed", agent: { ...coordinator, state: "finished" } });
  });
  server.gives.set(LINE, [aRunOf("talk", 1, { state: "finished", answer: "Done." })]);
  await tell({ what: "run", run_id: "talk-1", thread_id: "talk", project_id: "parking" });
  expect(turn(1).getByText("Done.")).toBeTruthy();
  expect(field("Message to 1 coordinator").value).toBe(message);
  expect(turn(1).getByRole<HTMLButtonElement>("button", { name: "Send" }).disabled).toBe(true);
  fill("To the coordinator", "Open on Sundays too.");
  await press("Use it as the next task");
  expect(field("To the coordinator").value).toBe(`Open on Sundays too.\n\n${message}`);
  expect(page().queryByLabelText("Message to 1 coordinator")).toBeNull();
  expect(server.sent).toEqual([]);
});

test("a text to the coordinator lets a held console go on", async () => {
  give([aRunOf("talk", 1, { state: "finished" })], {
    held_by: "talk-1",
    held_for: "notices",
  });
  await open();
  expect(
    page().getByText(/several times in a row without a text of yours/),
  ).toBeTruthy();
  fill("To the coordinator", "Go on.");
  await press("Send");
  expect(server.sent).toEqual([
    {
      method: "POST",
      path: LINE,
      body: { task: "Go on.", let_line_go_on: true },
    },
  ]);
  expect(field("To the coordinator").value).toBe("");
});

test("a console that failed says so", async () => {
  const failure = {
    error: "CopyError",
    message: "This worker has no repository with the name cars.",
  };
  give([aRunOf("talk", 1, { state: "failed", failure })], {
    held_by: "talk-1",
    held_for: "failure",
  });
  await open();
  expect(page().getByText(/^Run 1 failed\. The line is held/)).toBeTruthy();
  expect(turn(1).getByText("The agent failed with CopyError")).toBeTruthy();
  expect(turn(1).getByText(failure.message)).toBeTruthy();
  await press("Let the line go on");
  expect(server.sent.map((one) => one.path)).toEqual([
    "/api/threads/talk/go-on",
  ]);
});

test("the oldest runs of a long talk are shown when a person asks", async () => {
  give(
    Array.from({ length: 25 }, (_, index) =>
      aRunOf("talk", index + 1, { state: "finished" }),
    ),
  );
  await open();
  expect(page().getAllByRole("article")).toHaveLength(20);
  expect(server.asked).not.toContain("/api/runs/talk-1/events?limit=1000");
  const talk = page().getByRole("log");
  const rest = () =>
    page().queryByRole("button", { name: "Show more" })?.parentElement?.textContent;
  // The older ones come in above, and so the line stands there.
  expect(rest()).toBe("20 of 25Show more");
  expect(talk.querySelector(".sofar")?.previousElementSibling).toBeNull();
  await press("Show more");
  expect(page().getAllByRole("article")).toHaveLength(25);
  expect(rest()).toBeUndefined();
});

test("a new run of a long talk takes none away that a person sees", async () => {
  const some = (count: number) =>
    Array.from({ length: count }, (_, index) =>
      aRunOf("talk", index + 1, { state: "finished" }),
    );
  give(some(50));
  await open();
  const rest = () => page().getByRole("button", { name: "Show more" }).parentElement?.textContent;
  await press("Show more");
  expect(rest()).toBe("40 of 50Show more");
  give(some(51));
  await tell({ what: "run", run_id: "talk-51", thread_id: "talk", project_id: "parking" });
  expect(rest()).toBe("41 of 51Show more");
});

test("a person decides on the page of the console", async () => {
  const ways = { project_id: "parking", project: "parking", place: 1 };
  give([], {}, CARS);
  server.gives.set("/api/waiting?project=parking", [
    aQuestion("cars-1", { ...ways, thread_id: "cars", thread: "Count cars" }),
    aQuestion("talk-1", {
      ...ways,
      thread_id: "talk",
      thread: "Console",
      question: "Is it right?",
      agent: "coordinator",
    }),
  ]);
  await open();
  const waiting = within(
    page().getByRole("region", { name: "Waiting for you" }),
  );
  const [ofThread, ofCoordinator] = waiting.getAllByRole("article");
  expect(ofThread?.textContent).toContain("was not told of this question");
  expect(ofCoordinator?.textContent).toContain(
    "The agent coordinator asks you",
  );
  expect(ofCoordinator?.textContent).not.toContain("was not told");
  if (ofThread === undefined) throw new Error("The entry is missing.");
  const entry = within(ofThread);
  expect(entry.getByRole("link", { name: "Run 1" }).getAttribute("href")).toBe(
    "#/runs/cars-1",
  );
  fireEvent.change(entry.getByLabelText("Answer"), {
    target: { value: "Both." },
  });
  fireEvent.click(entry.getByRole("button", { name: "Send the answer" }));
  await settle();
  expect(server.sent).toEqual([
    {
      method: "POST",
      path: "/api/agents/agent%20of%20cars-1/answer",
      body: { answer: "Both." },
    },
  ]);
  server.gives.set("/api/waiting?project=parking", []);
  await tell({ what: "waiting" });
  expect(page().queryByRole("region", { name: "Waiting for you" })).toBeNull();
});

test("a person decides on a point for the memory on the page of the console", async () => {
  give([], {}, CARS);
  const point = aPoint(7, { state: "offered", reason: "It cost an hour." });
  const question = aPointQuestion([{ ...point, entries: [] }], { question: "Keep it?" });
  server.gives.set("/api/waiting/points?project=parking", [question]);
  await open();
  const waiting = within(page().getByRole("region", { name: "Waiting for you" }));
  const card = waiting.getByRole("article");
  // It stands above the field, so the reasons are folded there.
  const why = within(card).getByText("Why, and what it rests on").closest("details");
  expect(why?.open).toBe(false);
  expect(why?.textContent).toContain("It cost an hour.");
  // No run waits for it, so nobody else could answer.
  expect(card.textContent).not.toContain("was not told");
  await press("Take it in");
  server.gives.set("/api/waiting/points?project=parking", []);
  await tell({ what: "memory", project_id: "parking" });
  expect(waiting.queryByRole("article")).toBeNull();
  expect(waiting.getAllByText("Taken in. Fact: point 7")).not.toHaveLength(0);
  await press("Undo");
  expect(server.sent.map((one) => one.path)).toEqual([
    "/api/points/7/decision",
    "/api/points/7/undo",
  ]);
  await press("Close");
  expect(page().queryByRole("region", { name: "Waiting for you" })).toBeNull();
});

const ASKED = aQuestion("cars-1", {
  thread_id: "cars",
  question: "Which one?\n\nAll.",
});
const TOLD = [aNotice({ reason: "asks", text: "Which one?\n\nAll." })];

test.each<
  [string, Partial<Project>, Partial<Thread>, Partial<RunOfThread> | null]
>([
  ["a person answers every question", { questions: "manual" }, {}, null],
  ["was not told", {}, {}, null],
  [
    "was not told",
    {},
    {},
    { notices: [aNotice({ reason: "asks", text: "Why?" })] },
  ],
  ["reads this question next", {}, {}, { state: "waiting", notices: TOLD }],
  [
    "Its console is held",
    {},
    { held_by: "a" },
    { state: "waiting", notices: TOLD },
  ],
  ["is at this question", {}, {}, { state: "running", notices: TOLD }],
  ["left it open", {}, {}, { state: "finished", notices: TOLD }],
])("the page says who has a question: %s", (said, project, console, run) => {
  const word = whoHas(
    ASKED,
    aProject("parking", project),
    aThread("talk", { ...CONSOLE, ...console }),
    run === null ? [] : [aRunOf("talk", 1, run)],
  );
  expect(word).toContain(said);
});

const OF_FAILURE = [aNotice({ reason: "failed", run_id: "cars-1", text: "" })];
const HELD = aHeldLine("cars", { thread: "Count cars", held_by: "cars-1" });

test.each<
  [string | undefined, Partial<Project>, Partial<Thread>, Partial<RunOfThread> | null]
>([
  ["was not told of it", {}, {}, null],
  ["was not told of it", {}, {}, { notices: [aNotice({ run_id: "cars-1" })] }],
  ["reads of it next. You can let", {}, {}, { state: "waiting", notices: OF_FAILURE }],
  [
    "Its console is held",
    {},
    { held_by: "a" },
    { state: "waiting", notices: OF_FAILURE },
  ],
  ["is at it. You can let", {}, {}, { state: "opened", notices: OF_FAILURE }],
  ["left the line held", {}, {}, { state: "finished", notices: OF_FAILURE }],
  // The coordinator hears of nothing in this project.
  [undefined, { notices: false }, {}, null],
])("the page says who else lets a line go on: %s", (said, project, console, run) => {
  const word = whoLets(
    HELD,
    aProject("parking", project),
    aThread("talk", { ...CONSOLE, ...console }),
    run === null ? [] : [aRunOf("talk", 1, run)],
    CARS,
  );
  if (said === undefined) expect(word).toBeUndefined();
  else expect(word).toContain(said);
});

test("a thread of a person goes on with a person alone", () => {
  const told = [aRunOf("talk", 1, { state: "waiting", notices: OF_FAILURE })];
  const of = (thread: Thread | undefined) =>
    whoLets(HELD, aProject("parking"), aThread("talk", CONSOLE), told, thread);
  expect(of(aThread("cars", { opened_by: "person" }))).toBeUndefined();
  expect(of(undefined)).toBeUndefined();
});

test("a thread that is held stands above the field of the console", async () => {
  give([aRunOf("talk", 1, { state: "finished", notices: OF_FAILURE })], {}, CARS);
  const cars = aThreadInPage("cars", { ...CARS, standing: "held", in_line: 1 });
  giveAtWork({ waiting: [cars], open: [cars] });
  server.gives.set("/api/waiting/lines?project=parking", [HELD]);
  await open();
  const waiting = within(page().getByRole("region", { name: "Waiting for you" }));
  const entry = waiting.getByRole("article", { name: /^The held line of Count cars/ });
  expect(entry.textContent).toContain("so 1 task waits until the line goes on.");
  expect(entry.textContent).toContain("It waits for you.");
  // Beside the talk the thread stands with those that need a person.
  const beside = within(page().getByRole("region", { name: "Threads at work" }));
  const group = within(beside.getByRole("group", { name: "Waiting for you" }));
  expect(group.getByRole("link").textContent).toContain("Count cars");
  await press("Let the line go on");
  expect(server.sent.map((one) => one.path)).toEqual(["/api/threads/cars/go-on"]);
});

test("a result that did not arrive stands above the field of the console", async () => {
  give([aRunOf("talk", 1, { state: "finished" })], {}, { ...CARS, state: "closed" });
  server.gives.set("/api/waiting/results?project=parking", [
    aMissingResult("cars", { thread: "Count cars" }),
  ]);
  await open();
  const waiting = within(page().getByRole("region", { name: "Waiting for you" }));
  const entry = waiting.getByRole("article", { name: /^The result of Count cars/ });
  // The coordinator has no tool to ask for it, so nobody else is named.
  expect(entry.textContent).not.toContain("coordinator");
  await press("Try again");
  expect(server.sent.map((one) => one.path)).toEqual(["/api/threads/cars/bring-in"]);
});

test("a closed thread stands beside the talk while a task waits in its line", async () => {
  const waits = { ...CARS, state: "closed", held_by: "cars-1" } as const;
  give([], {}, waits, aThread("old", { state: "closed" }));
  giveAtWork({
    waiting: [aThreadInPage("cars", { ...waits, standing: "held", in_line: 1 })],
  });
  server.gives.set("/api/waiting/lines?project=parking", [HELD]);
  await open();
  const beside = within(page().getByRole("region", { name: "Threads at work" }));
  expect(beside.getAllByRole("link").map((link) => link.textContent)).toEqual([
    "Count cars1 in lineheld",
    "All threads",
  ]);
});

test("the held line of the console itself stands on its page once", async () => {
  give([aRunOf("talk", 1, { state: "failed" }), aRunOf("talk", 2, { state: "waiting" })], {
    held_by: "talk-1",
    held_for: "failure",
  });
  server.gives.set("/api/waiting/lines?project=parking", [
    aHeldLine("talk", { kind: "console", thread: "Console", held_by: "talk-1" }),
  ]);
  await open();
  expect(page().getByText(/^Run 1 failed\. The line is held.* 1 in line\.$/)).toBeTruthy();
  expect(page().queryByRole("region", { name: "Waiting for you" })).toBeNull();
  expect(page().getAllByRole("button", { name: "Let the line go on" })).toHaveLength(1);
});

test("the threads that are open stand beside the talk", async () => {
  give([], {}, CARS, aThread("old", { state: "closed" }));
  const cars = aThreadInPage("cars", { ...CARS, standing: "working", in_line: 1 });
  giveAtWork({ working: [cars], open: [cars] }, 1);
  await open();
  const threads = within(page().getByRole("region", { name: "Threads at work" }));
  // The thread works, so it stands under that word.
  const working = within(threads.getByRole("group", { name: "Working" }));
  const [row] = working.getAllByRole("link");
  expect([row?.getAttribute("href"), row?.textContent]).toEqual([
    "#/threads/cars",
    "Count cars1 in linerunning",
  ]);
  expect(threads.queryByRole("group", { name: "Open" })).toBeNull();
  const all = threads.getByRole("link", { name: "All threads" });
  expect(all.getAttribute("href")).toBe("#/projects/parking/threads");
  expect(all.parentElement?.textContent).toBe("All threads, 1 is closed");
});

test("ten threads stand beside the talk at most, those first that need a person", async () => {
  const asks = aThreadInPage("asks", { standing: "asks" });
  const works = aThreadInPage("works", { standing: "working" });
  const others = Array.from({ length: 14 }, (_, at) => aThreadInPage(`open-${String(at + 1)}`));
  const beside = () => page().getByRole("region", { name: "Threads at work" });
  const titles = () =>
    within(beside())
      .getAllByRole("link")
      .map((one) => one.firstChild?.textContent);
  const last = () => beside().querySelector(".hint")?.textContent;
  // An agent that asks is at work too. Both threads are older than all the others.
  const give = (count: number, closed: number) => {
    const open = [...others.slice(0, count), works, asks];
    giveAtWork({ waiting: [asks], working: [works, asks], open }, closed);
  };
  give(14, 1);
  await open();
  expect(titles()).toEqual([
    "thread asks",
    "thread works",
    ...others.slice(0, 8).map(({ title }) => title),
    "6 more are open",
  ]);
  expect(last()).toBe("6 more are open, 1 is closed");
  const way = within(beside()).getByRole("link", { name: "6 more are open" });
  expect(way.getAttribute("href")).toBe("#/projects/parking/threads");
  cleanup();
  give(9, 0);
  await open();
  expect(last()).toBe("1 more is open");
  cleanup();
  // Ten of them stand there whole.
  give(8, 0);
  await open();
  expect(titles()).toHaveLength(11);
  expect(last()).toBe("All threads");
});

test("the threads beside the talk come in pages, and the runs of the project do not", async () => {
  // Its last run can be older than any list of runs reaches.
  giveAtWork({ open: [aThreadInPage("old", { standing: "failed" })] });
  await open();
  const threads = () => page().getByRole("region", { name: "Threads at work" });
  expect(within(threads()).getAllByRole("link")[0]?.textContent).toBe("thread oldfailed");
  const asked = (path: string) => server.asked.filter((one) => one.startsWith(path));
  expect(asked("/api/projects/parking/threads/page?").sort()).toEqual(
    expect.arrayContaining(
      ["open", "waiting", "working"].map(
        (state) => `/api/projects/parking/threads/page?state=${state}&most=10`,
      ),
    ),
  );
  expect(asked("/api/runs?project=")).toEqual([]);
  // A run that begins changes how its thread stands.
  const works = aThreadInPage("old", { standing: "working" });
  giveAtWork({ working: [works], open: [works] });
  await tell({ what: "run", project_id: "parking", thread_id: "old" });
  expect(within(threads()).getAllByRole("link")[0]?.textContent).toBe("thread oldrunning");
});

test("the list beside the talk says when it loads and never counts below zero", async () => {
  // An error of the server is asked again, so the list goes on loading.
  server.gives.set("/api/projects/parking/threads/page?state=open", new Refusal(500, null));
  await open();
  const threads = page().getByRole("region", { name: "Threads at work" });
  expect(threads.textContent).toBe("Threads at workThe threads are loading.");
  cleanup();
  // The three answers do not come at the same time.
  giveAtWork({ working: [aThreadInPage("begun", { standing: "working" })] });
  await open();
  expect(page().getByRole("link", { name: "All threads" })).toBeTruthy();
});

test("a closed thread stands beside the talk while an agent brings its result in", async () => {
  giveMoving();
  const joining = {
    state: "joining",
    taken: true,
    commit: null,
    start_branch: "main",
  } as const;
  const closed = { state: "closed", result: joining } as const;
  give(
    [],
    {},
    aThread("works", closed),
    aThread("asks", closed),
    // Another result is brought in before this one. No agent works in it yet.
    aThread("queued", closed),
    aThread("old", { state: "closed", result: { ...joining, state: "brought_in" } }),
  );
  const asks = aThreadInPage("asks", { ...closed, standing: "asks" });
  const works = aThreadInPage("works", { ...closed, standing: "working" });
  giveAtWork({ waiting: [asks], working: [works, asks] }, 4);
  await open();
  const threads = within(page().getByRole("region", { name: "Threads at work" }));
  const rows = (group: string) =>
    within(threads.getByRole("group", { name: group }))
      .getAllByRole("link")
      .map((row) => row.textContent);
  expect(rows("Waiting for you")).toEqual(["thread asksasks"]);
  expect(rows("Working")).toEqual([
    "thread worksbeing brought together",
    "thread queuedbeing brought together",
  ]);
  expect(threads.queryByRole("group", { name: "Open" })).toBeNull();
  // They are closed nevertheless.
  const all = threads.getByRole("link", { name: "All threads" });
  expect(all.parentElement?.textContent).toBe("All threads, 4 are closed");
});

test("a closed thread whose agent still works says so", async () => {
  // Its result was given up while a run was at work.
  const works = aThreadInPage("works", { state: "closed", standing: "working" });
  giveAtWork({ working: [works] }, 1);
  await open();
  const threads = within(page().getByRole("region", { name: "Threads at work" }));
  const working = within(threads.getByRole("group", { name: "Working" }));
  expect(working.getByRole("link").textContent).toBe("thread worksrunning");
});

function giveMoving() {
  server.gives.set(
    "/api/projects/parking",
    aProject("parking", { repository: "Parking" }),
  );
}

const OUTSIDE = "/api/projects/parking/threads/page?state=outside&most=5";

test("the threads whose work the start lacks stand beside the talk", async () => {
  giveMoving();
  const thread = (id: string, state: ResultOfThread["state"], changes = {}) => {
    const rest = { taken: state !== "not_asked", commit: null, start_branch: "main" };
    return aThreadInPage(id, {
      state: "closed",
      result: { state, ...rest },
      ...changes,
    });
  };
  const outside = [
    thread("again", "beside", { state: "open" }),
    thread("used", "in_use"),
    thread("lost", "failed"),
    thread("no", "not_asked"),
  ];
  const by_state = { ...aThreadPage(outside).by_state, outside: 4 };
  server.gives.set(OUTSIDE, aThreadPage(outside, { by_state }));
  await open();
  const left = within(page().getByRole("region", { name: "Results not brought in" }));
  const rows = () =>
    left.getAllByRole("link").map((row) => [row.getAttribute("href"), row.textContent]);
  const four = [
    ["#/threads/again", "thread againnot brought in"],
    ["#/threads/used", "thread usedstart in use"],
    ["#/threads/lost", "thread lostnot brought in"],
    ["#/threads/no", "thread nonot taken"],
  ];
  expect(rows()).toEqual(four);
  // One of them may have been brought in by hand. The words hold for it as well.
  expect(left.getByText(/^The server did not bring their work into the start/)).toBeTruthy();
  expect(left.queryByText(/New threads/)).toBeNull();

  // With more of them a link leads to the list that has them all.
  server.gives.set(
    OUTSIDE,
    aThreadPage(outside, { older: true, by_state: { ...by_state, outside: 12 } }),
  );
  await tell({ what: "thread", thread_id: "x", project_id: "parking" });
  expect(rows()).toEqual([...four, ["#/projects/parking/outside", "Show all 12"]]);
});

test("without such a thread, or where nothing moves, nothing is said of them", async () => {
  giveMoving();
  server.gives.set(OUTSIDE, aThreadPage([]));
  await open();
  expect(server.asked).toContain(OUTSIDE);
  expect(page().queryByRole("region", { name: "Results not brought in" })).toBeNull();

  cleanup();
  server.asked.length = 0;
  const remote = "https://git.example.org/one/parking.git";
  server.gives.set("/api/projects/parking", aProject("parking", { repository: "Parking", remote }));
  await open();
  expect(page().getByRole("region", { name: "Threads at work" })).toBeTruthy();
  expect(server.asked).not.toContain(OUTSIDE);
});

const NOTES = "/api/projects/parking/notes";

test("the notes stand beside the talk by their first lines, and lead to the memory", async () => {
  server.gives.set(NOTES, [aNote(57, "Goals\nCount the cars."), aNote(58, "Ask first.")]);
  await open();
  const notes = within(page().getByRole("region", { name: "Notes of the coordinator" }));
  const ways = () =>
    notes.getAllByRole("link").map((one) => [one.textContent, one.getAttribute("href")]);
  expect(ways()).toEqual([
    ["Goals", "#/projects/parking/memory/57"],
    ["Ask first.", "#/projects/parking/memory/58"],
    ["All of them in the memory", "#/projects/parking/memory/notes"],
  ]);
  expect(notes.queryByRole("button")).toBeNull();
  // The server tells of a change as of one of the memory.
  server.gives.set(NOTES, []);
  await tell({ what: "memory", project_id: "parking" });
  expect(notes.getByText("None yet.")).toBeTruthy();
  expect(ways()).toEqual([["Write one in the memory", "#/projects/parking/memory/notes"]]);

  // In an archived project nobody writes one.
  cleanup();
  const archived = aProject("parking", { archived_at: "2026-01-03T03:04:05Z" });
  server.gives.set("/api/projects/parking", archived);
  await open();
  const box = page().getByRole("region", { name: "Notes of the coordinator" });
  expect(box.textContent).toBe("Notes of the coordinatorNone yet.");
});

const NEW = "The link docs has a new address.";
const LOST = "It does not lead into the network of the workers any more. Only the person ...";

test("a turn shows which links the coordinator added, changed and removed", async () => {
  give([aRunOf("talk", 1, { state: "finished" })]);
  const [docs, old] = ["https://docs.example.org/", "https://old.example.org/docs"];
  server.gives.set(
    "/api/runs/talk-1/events?limit=1000",
    calls(
      ["add_link", { name: "docs", address: docs }, "The link docs is added. The agents ..."],
      ["add_link", { name: "docs", address: docs }, `${NEW} The old one was:\n${old}`],
      ["add_link", { name: "docs", address: docs }, `${NEW} ${LOST} The old one was:\n${old}`],
      ["remove_link", { name: "docs" }, `The link docs is removed. Its address was:\n${docs}`],
      ["add_link", { name: "x", address: old }, "No person asked for this in this run.", true],
      ["remove_link", { name: "x" }, "The project has no link x.", true],
    ),
  );
  await open();
  const acts = within(turn(1).getByRole("list", { name: "What the coordinator did" }));
  expect(acts.getAllByRole("listitem").map((one) => one.textContent)).toEqual([
    `link addeddocs${docs}`,
    `link changeddocs${docs}Its address before was ${old}`,
    `link changeddocs${docs}It may not lead inside the network of the workers any more. ` +
      `Its address before was ${old}`,
    `link removeddocs${docs}`,
    `not done: link addedx${old}No person asked for this in this run.`,
    "not done: link removedxThe project has no link x.",
  ]);
  // What is there now leads to the links of the project. An address is a text alone.
  const ways = acts.getAllByRole("link").map((one) => [one.textContent, one.getAttribute("href")]);
  const way = ["docs", "#/projects/parking/attachments/links"];
  expect(ways).toEqual([way, way, way]);
});

test("a run that ended before it began says that nobody read its notices", async () => {
  const stopped = { state: "stopped", entered_by: "server", notices: TOLD } as const;
  give([aRunOf("talk", 1, stopped), aRunOf("talk", 2, stopped)]);
  // The coordinator was at work in the second one when a person stopped it.
  server.gives.set("/api/runs/talk-1/events?limit=1000", []);
  server.gives.set("/api/runs/talk-2/events?limit=1000", calls(["list_threads", {}, "None."]));
  await open();
  const words = "It ended before it began, so the coordinator did not read this.";
  expect(turn(1).getByText(words)).toBeTruthy();
  expect(turn(2).queryByText(words)).toBeNull();
});

test("a turn shows which results the coordinator removed", async () => {
  give([aRunOf("talk", 1, { state: "finished" })]);
  const stays = "The file docs/ABOUT.md in the repository stays as it is.";
  const names = "The person has not named this file. Ask with ask_above and name it.";
  const removed = (name: string, rest: string) => `The result ${name} is removed. ${rest}`;
  server.gives.set(
    "/api/runs/talk-1/events?limit=1000",
    calls(
      ["remove_result", { name: "a.csv" }, removed("a.csv", "Its 3 versions are gone.")],
      ["remove_result", { name: "b.md" }, removed("b.md", `It had one version. ${stays}`)],
      // Words that the page does not know stay whole.
      ["remove_result", { name: "c.md" }, "c.md is gone."],
      ["remove_result", { name: "d.md" }, names, true],
    ),
  );
  await open();
  const acts = within(turn(1).getByRole("list", { name: "What the coordinator did" }));
  expect(acts.getAllByRole("listitem").map((one) => one.textContent)).toEqual([
    "result removeda.csvIts 3 versions are gone.",
    `result removedb.mdIt had one version. ${stays}`,
    "result removedc.mdc.md is gone.",
    `not done: result removedd.md${names}`,
  ]);
  expect(acts.queryByRole("link")).toBeNull();
});

test("a turn shows what the coordinator did with attachments", async () => {
  give([aRunOf("talk", 1, { state: "finished" })]);
  server.gives.set(
    "/api/runs/talk-1/events?limit=1000",
    calls(
      ["save_attachment", { name: "rules.md", text: "# Rules" }, "rules.md was saved."],
      ["remove_attachment", { name: "old.md" }, "The attachment old.md is removed. It had one version."],
    ),
  );
  await open();
  const acts = within(turn(1).getByRole("list", { name: "What the coordinator did" }));
  expect(acts.getAllByRole("listitem").map((one) => one.textContent)).toEqual([
    "attachment savedrules.mdWhat it wrote# Rules",
    "attachment removedold.mdIt had one version.",
  ]);
  // What is there now leads to its part of the attachments.
  const ways = acts.getAllByRole("link").map((one) => [one.textContent, one.getAttribute("href")]);
  expect(ways).toEqual([["rules.md", "#/projects/parking/attachments"]]);
});

test("a turn shows what the coordinator changed in the instructions", async () => {
  give([aRunOf("talk", 1, { state: "finished" })]);
  const done =
    "The instructions of the project are changed. Every agent that begins from now on gets" +
    " them. Tell the person word for word what you changed.";
  const unseen = "The person has not seen these words in this run. Ask with ask_above.";
  server.gives.set(
    "/api/runs/talk-1/events?limit=1000",
    calls(
      ["change_instructions", { new: "Write English.", passage: null }, `${done} There were none before.`],
      [
        "change_instructions",
        { new: "Write German.", passage: "Write English." },
        `${done} Before that they were:\n\nWrite English.\n\nTest first.`,
      ],
      [
        "change_instructions",
        { new: "", passage: "Test first." },
        `${done} Before that they were:\n\nWrite German.\n\nTest first.`,
      ],
      ["change_instructions", { new: "Push at once.", passage: null }, unseen, true],
    ),
  );
  await open();
  const acts = within(turn(1).getByRole("list", { name: "What the coordinator did" }));
  const way = "Instructions of the project";
  expect(acts.getAllByRole("listitem").map((one) => one.textContent)).toEqual([
    `instructions changed${way}What it added at the endWrite English.` +
      "The project had no instructions before.",
    `instructions changed${way}What stood thereWrite English.What stands there nowWrite German.` +
      "All the instructions as they were beforeWrite English.\n\nTest first.",
    `instructions changed${way}What it took outTest first.` +
      "All the instructions as they were beforeWrite German.\n\nTest first.",
    `not done: instructions changed${unseen}What it added at the endPush at once.`,
  ]);
  const ways = acts.getAllByRole("link").map((one) => one.getAttribute("href"));
  expect(ways).toEqual(Array(3).fill("#/projects/parking/instructions"));
});

test("a turn shows which file the coordinator could not save, and why", async () => {
  const files = [aFile("plan.md", { version: 2, run_id: "talk-1", by_coordinator: true })];
  give([aRunOf("talk", 1, { state: "finished", answer: "The plan is written.", files })]);
  const saved = "plan.md was saved to the files of the project as version 2.";
  const twice = "The passage stands in plan.md more than once. Give more of the text around it.";
  server.gives.set(
    "/api/runs/talk-1/events?limit=1000",
    calls(
      ["save_text", { name: "plan.docx", text: "# Plan" }, "A text cannot become this.", true],
      ["save_text", { name: "plan.md", text: "# Plan" }, saved],
      ["change_project_file", { name: "plan.md", passage: "a", new: "b" }, twice, true],
      ["change_project_file", { name: "plan.md", passage: "ab", new: "b" }, saved],
    ),
  );
  await open();
  // What was saved stands once, with the files of the run.
  expect(filesOf(1)).toEqual(["plan.md"]);
  const acts = within(turn(1).getByRole("list", { name: "What the coordinator did" }));
  expect(acts.getAllByRole("listitem").map((one) => one.textContent)).toEqual([
    "not done: file savedplan.docxA text cannot become this.What it wrote# Plan",
    `not done: file changedplan.md${twice}`,
  ]);
});

test("a turn shows what the coordinator did with its notes", async () => {
  give([aRunOf("talk", 1, { state: "finished" })]);
  server.gives.set(
    "/api/runs/talk-1/events?limit=1000",
    calls(
      ["write_note", { text: "Goals\nCount." }, "Note 57 is written."],
      ["change_point", { point: 57, text: "Goals\nCount all." }, "Note 57 is changed."],
      ["take_back_point", { point: 58, reason: "It is done." }, "Note 58 is taken back."],
      ["write_note", { text: "x" }, "There are 30 notes, which is the limit.", true],
      // Both have to do with other points, and stand in the line of the points.
      ["change_point", { point: 9, text: "x" }, "Point 9 is changed."],
      ["take_back_point", { point: 9 }, "Point 9 is taken back."],
      // The words of a person can begin like those of the server.
      ["ask_above", { question: "Which?" }, "Note 57 is wrong."],
    ),
  );
  server.gives.set("/api/points/58", aNote(58, "Ask first.\nThen go on.", { state: "taken_back" }));
  await open();
  const acts = within(turn(1).getByRole("list", { name: "What the coordinator did" }));
  expect(acts.getAllByRole("listitem").map((one) => one.textContent)).toEqual([
    "wrote a noteGoalsWhat it wroteGoals\nCount.",
    "changed a noteGoalsWhat it wroteGoals\nCount all.",
    "took a note backAsk first.It is done.",
    "not done: noteThere are 30 notes, which is the limit.What it wrotex",
    "asked youWhat it wroteWhich?Note 57 is wrong.",
  ]);
  expect(acts.getAllByRole("link").map((one) => one.getAttribute("href"))).toEqual([
    "#/projects/parking/memory/57",
    "#/projects/parking/memory/57",
    "#/projects/parking/memory/58",
  ]);
});

test("the console is reached from the project, the bar and its thread", async () => {
  await open("#/projects/parking/threads");
  const way = page().getByRole("link", { name: "Console" });
  expect(way.getAttribute("href")).toBe("#/projects/parking");
  cleanup();
  server.gives.set("/api/projects", [aProject("parking"), aProject("trains")]);
  await open("#/threads/talk");
  // The thread of the console shows the console of its project.
  expect(page().getByRole("heading", { level: 1 }).textContent).toBe("parking");
  expect(page().getByRole("link", { name: "Console" }).getAttribute("aria-current")).toBe(
    "page",
  );
  cleanup();
  await open();
  const bar = within(screen.getByRole("navigation", { name: "Pages" }));
  expect(bar.getByRole("link", { name: "Console" }).getAttribute("aria-current")).toBe(
    "page",
  );
});

test("the console of an archived project shows the talk and takes no text", async () => {
  const archived = aProject("parking", { archived_at: "2026-01-03T03:04:05Z" });
  server.gives.set("/api/projects/parking", archived);
  give([
    aRunOf("talk", 1, {
      state: "finished",
      answer: "Done.",
      messages_not_taken: ["Use euros."],
    }),
  ]);
  await open();
  expect(turn(1).getByText("Done.")).toBeTruthy();
  expect(page().queryByLabelText("To the coordinator")).toBeNull();
  // There is no field that could take the message.
  expect(turn(1).getByText("Use euros.")).toBeTruthy();
  expect(turn(1).queryByRole("button")).toBeNull();
  expect(page().getByText("The project is archived. It takes no task.")).toBeTruthy();
  expect(page().getByText("archived").className).toBe("chip idle");

  // Without a talk nobody is asked for a goal, since no text can be entered.
  cleanup();
  give([]);
  await open();
  expect(page().getByText("Nothing was said yet.")).toBeTruthy();
});

test("a project that the server does not know is said", async () => {
  await open("#/consoles/other");
  expect(page().getByRole("alert").textContent).toContain(
    "no project with this id",
  );
});

test("the field of a run asks for its agents alone and shows how far they are", async () => {
  give([aRunOf("talk", 1, { state: "running" })]);
  await open();
  const socket = FakeSocket.ofRun("talk-1");
  expect(socket.url).toMatch(/\/api\/live\/runs\/talk-1\?after=9007199254740991$/);
  const agent = anAgent("one", null, { type: "coordinator", context_tokens: 1200 });
  act(() => {
    socket.send({ kind: "agent_changed", agent });
  });
  const progress = turn(1).getByRole("note", { name: "Progress of 1 coordinator" });
  expect(progress.textContent).toContain("Context:");
  expect(field("Message to 1 coordinator")).toBeTruthy();
});

test("one who reads the console sees what its coordinator asks", async () => {
  server.gives.set("/api/projects/parking", aProject("parking", { access: "read" }));
  give([aRunOf("talk", 1, { state: "running" })]);
  await open();
  const agent = anAgent("one", null, {
    type: "coordinator",
    state: "waiting",
    question: "Which rate?",
  });
  act(() => {
    FakeSocket.ofRun("talk-1").send({ kind: "agent_changed", agent });
  });
  const waits = within(page().getByRole("region", { name: "Waiting" }));
  expect(waits.getByText("Which rate?")).toBeTruthy();
  expect(waits.queryByRole("textbox")).toBeNull();
  expect(turn(1).getByText("asks")).toBeTruthy();
});

test("the owner gets the questions of the console from the list alone", async () => {
  give([aRunOf("talk", 1, { state: "running" })]);
  await open();
  const agent = anAgent("one", null, { state: "waiting", question: "Which rate?" });
  act(() => {
    FakeSocket.ofRun("talk-1").send({ kind: "agent_changed", agent });
  });
  expect(page().queryByRole("region", { name: "Waiting" })).toBeNull();
  expect(page().queryByText("Which rate?")).toBeNull();
});
