import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { OpenPoint, Point, PointQuestion } from "../api/types";
import { App } from "../App";
import { FakeServer, aPoint, aPointQuestion, join, settle, tell } from "../live/fakeServer";

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

const CENTS = aPoint(3, {
  level: "project",
  kind: "decision",
  text: "All amounts are kept in whole cents.",
});
const PLACES = aPoint(4, { level: "project", text: "There are 40 places." });

function offered(id: number, entries: Point[], changes: Partial<Point> = {}): OpenPoint {
  const point = aPoint(id, { level: "project", state: "offered", for_person: true });
  return { ...point, ...changes, entries };
}

/** One point about which the coordinator is unsure. */
function asked(point: OpenPoint, changes: Partial<PointQuestion> = {}): PointQuestion {
  return aPointQuestion([point], { question: "Which one holds?", ...changes });
}

const TENTHS = offered(7, [CENTS], {
  kind: "decision",
  text: "Amounts are kept in tenths of a cent.",
  reason: "The new prices need them.",
  evidence: [{ sort: "file", text: "prices.csv" }],
  work_missing: "not_in",
});

async function open(...questions: PointQuestion[]) {
  server.gives.set("/api/waiting/points", questions);
  window.location.hash = "#/waiting";
  render(<App />);
  await join();
}

/** The server decided, and what waits changed with it. */
async function goesOn(...questions: PointQuestion[]) {
  server.gives.set("/api/waiting/points", questions);
  await tell({ what: "memory", project_id: "parking" });
}

function page() {
  return within(screen.getByRole("main"));
}

function card() {
  return page().getByRole("article");
}

function choice(name: string) {
  return page().getByRole("region", { name });
}

async function press(name: string) {
  fireEvent.click(page().getByRole("button", { name }));
  await settle();
}

function fill(label: string, value: string) {
  fireEvent.change(page().getByLabelText(label), { target: { value } });
}

/** What was sent to the points, each with its path and its body. */
function sent() {
  return server.sent.map(({ method, path, body }) => [`${method} ${path}`, body]);
}

/** What a person did last, as the page says it. */
function said() {
  const [first] = page().queryAllByRole("button", { name: "Close" });
  return first?.parentElement?.querySelector("p")?.textContent ?? null;
}

test("a point stands beside the entry that it speaks against", async () => {
  await open(asked(TENTHS));
  const ways = within(card()).getAllByRole("link");
  expect(ways.map((link) => [link.textContent, link.getAttribute("href")])).toEqual([
    ["parking", "#/projects/parking"],
    ["thread fees", "#/threads/fees"],
    ["Run 1", "#/runs/first"],
  ]);
  expect(page().getByRole("heading", { name: "Which of these two holds?" })).toBeTruthy();
  expect(card().textContent).toContain("The coordinator says: Which one holds?");
  expect(choice("In the memory now").textContent).toContain(CENTS.text);
  const { textContent: text } = choice("New");
  expect(text).toContain("DecisionAmounts are kept in tenths of a cent.");
  expect(text).toContain("The new prices need them.");
  expect(text).toContain("It rests on the file prices.csv.");
  expect(text).toMatch(/From the thread thread fees, .*\. Its result is not brought in yet\./);
  expect(text).toContain("It takes the place of the old one. No agent gets the old one any more.");

  await press("Keep this one");
  const reason = "What the memory says stays as it is.";
  expect(sent()).toEqual([["POST /api/points/7/decision", { answer: "leave", reason }]]);
  // Nobody decides twice while the card is still there.
  const keep = page().getByRole<HTMLButtonElement>("button", { name: "Keep this one" });
  expect(keep.disabled).toBe(true);
  await goesOn();
  expect(page().queryByRole("article")).toBeNull();
  expect(said()).toBe("The entry stays. Left out: Decision: Amounts are kept in tenths of a cent.");
});

test("a person takes a decision back where it was made", async () => {
  await open(asked(TENTHS));
  await press("Take the new one");
  await goesOn();
  expect(said()).toBe("Taken in. Decision: Amounts are kept in tenths of a cent.");
  const detail = "Point 3 was changed with it and once more since. Take that back first.";
  server.answers.set("/api/points/7/undo", { status: 409, body: { detail } });
  await press("Undo");
  expect(page().getByRole("alert").textContent).toBe(detail);
  server.answers.delete("/api/points/7/undo");
  await press("Undo");
  expect(server.sent.at(-1)).toEqual({ method: "POST", path: "/api/points/7/undo", body: {} });
  await goesOn(asked(TENTHS));
  expect(said()).toBe("The decision is taken back.");
  expect(page().queryByRole("button", { name: "Undo" })).toBeNull();
  // The card can be used again.
  await press("Take the new one");
  expect(server.sent).toHaveLength(4);
  await press("Close");
  expect(said()).toBeNull();
});

test("what was done is said on its own page and only once", async () => {
  await open(asked(TENTHS));
  await press("Take the new one");
  await goesOn();
  expect(said()).not.toBeNull();
  window.location.hash = "#/overview";
  await settle();
  expect(said()).toBeNull();
  window.location.hash = "#/waiting";
  await settle();
  expect(said()).toBeNull();
});

test("the old entry can hold beside the new one", async () => {
  await open(asked(TENTHS));
  fireEvent.click(page().getByRole("checkbox", { name: "The old one holds too" }));
  expect(choice("New").textContent).toContain("Both are in the memory then.");
  await press("Take the new one");
  expect(sent()).toEqual([
    ["POST /api/points/7/decision", { answer: "take", both_hold: true }],
  ]);
});

test("a card names every entry that would lose its place", async () => {
  await open(asked(offered(7, [CENTS, PLACES])));
  expect(page().getByRole("heading", { name: "Which of these hold?" })).toBeTruthy();
  const { textContent: now } = choice("In the memory now");
  expect(now).toContain(CENTS.text);
  expect(now).toContain(PLACES.text);
  expect(choice("New").textContent).toContain(
    "It takes the place of these 2. No agent gets them any more.",
  );
  await press("Keep these");
  await goesOn();
  expect(said()).toBe("The entries stay. Left out: Fact: point 7");
});

test("the new one gets the pin of the entry whose place it takes", async () => {
  await open(asked(offered(7, [{ ...CENTS, pinned: true }])));
  expect(choice("In the memory now").textContent).toContain(
    "It is pinned and goes along with every task.",
  );
  expect(choice("New").textContent).toContain("It gets the pin when it fits.");
  fireEvent.click(page().getByRole("checkbox", { name: "The old one holds too" }));
  expect(choice("New").textContent).not.toContain("pin");
});

test("a card says when no entry loses its place", async () => {
  await open(asked(offered(7, [{ ...CENTS, state: "blocked" }])));
  expect(page().getByRole("heading", { name: "Should this go into the memory?" })).toBeTruthy();
  expect(choice("It speaks against this one").textContent).toMatch(/whole cents\..*blocked$/);
  expect(choice("New").textContent).toContain("No entry loses its place.");
  expect(page().queryByRole("checkbox")).toBeNull();
  await press("Take it in");
  expect(sent()).toEqual([["POST /api/points/7/decision", { answer: "take" }]]);
});

test("a card says that an offer goes when the point is taken in", async () => {
  const offer = aPoint(9, { level: "project", state: "offered", text: "There are 41 places." });
  await open(asked(offered(7, [offer], { kind: "decision" })));
  expect(page().getByRole("heading", { name: "Should this go into the memory?" })).toBeTruthy();
  const words = "It would take the place of this one. Nobody has decided on that yet:";
  expect(card().textContent).toContain(`${words}FactThere are 41 places.`);
  expect(card().textContent).toContain(
    "The agents of every thread can look it up. That one is out of date then.",
  );
  await press("I write the entry myself");
  expect(card().textContent).toMatch(/as you write it, and takes the place of that one\./);
  await press("Cancel");
  await press("Take it in");
  expect(sent()).toEqual([["POST /api/points/7/decision", { answer: "take" }]]);
});

test("a decision binds all later work", async () => {
  await open(asked(offered(7, [], { kind: "decision" })));
  const heading = "Should this hold for all later work?";
  expect(page().getByRole("heading", { name: heading })).toBeTruthy();
  expect(card().textContent).toContain("Its own thread alone keeps it.");
  await press("Leave it out");
  expect(sent()).toEqual([["POST /api/points/7/decision", { answer: "leave" }]]);
  await goesOn();
  expect(said()).toBe("Left out. Decision: point 7");
});

test("a point of the console leads to its run there", async () => {
  await open(asked(offered(7, []), { thread_id: null, thread: null }));
  const ways = within(card()).getAllByRole("link");
  expect(ways.map((link) => link.textContent)).toEqual(["parking", "Run 1 of the console"]);
  expect(card().textContent).toContain("No later agent reads it.");
});

test("a person writes the entry in other words", async () => {
  await open(asked(TENTHS));
  await press("Neither, I write the entry myself");
  const form = page().getByRole("form", { name: "The entry in your words" });
  // It begins with the words of the point.
  const field = within(form).getByLabelText<HTMLTextAreaElement>("What the agents should know");
  expect(field.value).toBe(TENTHS.text);
  expect(form.textContent).toContain(
    "It holds at once, word for word as you write it, and takes the place of the old one.",
  );
  fill("What the agents should know", "  Prices alone have tenths of a cent. ");
  fireEvent.change(within(form).getByLabelText("Kind"), { target: { value: "fact" } });
  fill("When an agent needs it", "Read before you round a fee.");
  fill("Why you decide so", "The sum is rounded.");
  const detail = "The entry holds what looks like a password.";
  server.answers.set("/api/points/7/decision", { status: 409, body: { detail } });
  await press("Write the entry");
  expect(page().getByRole("alert").textContent).toBe(detail);
  expect(field.value).toBe("  Prices alone have tenths of a cent. ");
  server.answers.delete("/api/points/7/decision");
  await press("Write the entry");
  expect(server.sent.at(-1)?.body).toEqual({
    answer: "take",
    kind: "fact",
    text: "Prices alone have tenths of a cent.",
    line: "Read before you round a fee.",
    reason: "The sum is rounded.",
  });
  await goesOn();
  expect(said()).toBe("Written. Fact: Prices alone have tenths of a cent.");
});

test("a point keeps a kind that no form offers any more", async () => {
  await open(asked(offered(7, [], { kind: "question" })));
  await press("I write the entry myself");
  const form = within(page().getByRole("form", { name: "The entry in your words" }));
  expect(form.getByLabelText<HTMLSelectElement>("Kind").value).toBe("question");
  await press("Write the entry");
  expect(server.sent.at(-1)?.body).toMatchObject({ kind: "question", text: "point 7" });
});

test("a person changes the instructions that a point speaks against", async () => {
  const instructions = "A report goes out as a PDF.";
  const point = offered(7, [], { text: "The report has to be a spreadsheet." });
  await open(asked(point, { instructions }));
  expect(page().getByRole("heading", { name: "Do the instructions still hold?" })).toBeTruthy();
  expect(choice("The instructions now").textContent).toContain(instructions);
  expect(page().queryByRole("button", { name: /I write the entry myself/ })).toBeNull();
  await press("Change the instructions");
  const field = page().getByLabelText<HTMLTextAreaElement>("Instructions of the project");
  expect(field.value).toBe(instructions);
  fill("Instructions of the project", "A report goes out as a spreadsheet.");
  await press("Keep the instructions");
  expect(sent()).toEqual([
    ["PATCH /api/projects/parking", { instructions: "A report goes out as a spreadsheet." }],
    [
      "POST /api/points/7/decision",
      { answer: "leave", reason: "The instructions of the project hold it now." },
    ],
  ]);
  await goesOn();
  expect(said()).toBe(
    "The instructions are changed. Left out: Fact: The report has to be a spreadsheet.",
  );
  // The undo of a point does not bring the instructions back.
  expect(page().queryByRole("button", { name: "Undo" })).toBeNull();
});

test("the page says that the instructions are changed when somebody else was faster", async () => {
  await open(asked(offered(7, []), { instructions: "A report goes out as a PDF." }));
  const detail = "It was decided on point 7 already. It was left out, by a person.";
  server.answers.set("/api/points/7/decision", { status: 409, body: { detail } });
  await press("Change the instructions");
  await press("Keep the instructions");
  expect(server.sent.map((one) => one.method)).toEqual(["PATCH", "POST"]);
  const words = `The instructions are changed. ${detail}`;
  expect(page().getByRole("alert").textContent).toBe(words);
  await goesOn();
  expect(said()).toBe(words);
});

test("the instructions can stay as they are", async () => {
  await open(asked(offered(7, [PLACES]), { instructions: "A report goes out as a PDF." }));
  expect(card().textContent).toContain(
    "It also speaks against this entry, which stays as it is:FactThere are 40 places.",
  );
  await press("Keep them as they are");
  const reason = "The instructions of the project stay as they are.";
  expect(sent()).toEqual([["POST /api/points/7/decision", { answer: "leave", reason }]]);
});

/** Give a verdict on the point with this text. */
async function say(text: string, verdict: string) {
  const picks = page().getByRole("group", { name: `Verdict on: ${text}` });
  fireEvent.click(within(picks).getByRole("button", { name: verdict }));
  await settle();
}

test("a person decides on the points of a thread in one go", async () => {
  const points = [offered(7, [PLACES]), offered(8, []), offered(9, [])];
  await open(aPointQuestion(points));
  const heading = "Which of these 3 points should later threads know?";
  expect(page().getByRole("heading", { name: heading })).toBeTruthy();
  const decide = () => page().getByRole<HTMLButtonElement>("button", { name: /^Decide/ });
  expect(decide().disabled).toBe(true);
  await say("point 7", "Both hold");
  await say("point 8", "Leave it out");
  expect(decide().textContent).toBe("Decide on 2 of 3");
  await press("Decide on 2 of 3");
  expect(sent()).toEqual([
    ["POST /api/points/7/decision", { answer: "take", both_hold: true }],
    ["POST /api/points/8/decision", { answer: "leave" }],
  ]);
  await goesOn(aPointQuestion([offered(9, [])]));
  expect(said()).toBe("1 taken in, 1 left out.");
  expect(page().getByRole("heading", { name: "Should later threads know this?" })).toBeTruthy();
  expect(card().textContent).toContain("An agent of this thread marked it.");
  // A later decision can hang on an earlier one, so the last one goes first.
  await press("Undo");
  expect(sent().slice(2)).toEqual([
    ["POST /api/points/8/undo", {}],
    ["POST /api/points/7/undo", {}],
  ]);
  expect(said()).toBe("The decisions are taken back.");
});

test("two new points can take the place of one entry together", async () => {
  await open(aPointQuestion([offered(7, [PLACES]), offered(8, [PLACES])]));
  await say("point 7", "Take the new one");
  await say("point 8", "Take the new one");
  await press("Decide");
  // The second one would take the place of the first otherwise.
  expect(sent()).toEqual([
    ["POST /api/points/7/decision", { answer: "take" }],
    ["POST /api/points/8/decision", { answer: "take", both_hold: true }],
  ]);
});

test("an offer that would lose its place has its own verdict in the same card", async () => {
  const [older, newer] = [offered(7, []), offered(9, [])];
  await open(aPointQuestion([offered(7, [newer]), offered(9, [older])]));
  const words = /^It would take the place of this one\. Nobody has decided on that yet:$/;
  expect(page().getAllByText(words)).toHaveLength(2);
  await say("point 7", "Take it in");
  await press("Decide on 1 of 2");
  expect(sent()).toEqual([["POST /api/points/7/decision", { answer: "take" }]]);
  await goesOn(aPointQuestion([offered(7, [newer]), offered(9, [older])]));
  await say("point 9", "Leave it out");
  await press("Decide");
  expect(sent().slice(1)).toEqual([
    ["POST /api/points/7/decision", { answer: "take", both_hold: true }],
    ["POST /api/points/9/decision", { answer: "leave" }],
  ]);
});

test("a point on which somebody else decided does not stop the others", async () => {
  await open(aPointQuestion([offered(7, []), offered(8, [])]));
  const detail = "It was decided on point 7 already. It was left out, by the coordinator.";
  server.answers.set("/api/points/7/decision", { status: 409, body: { detail } });
  await say("point 7", "Take it in");
  await say("point 8", "Take it in");
  await press("Decide");
  expect(server.sent).toHaveLength(2);
  await goesOn();
  expect(said()).toBe(`1 taken in. ${detail}`);
});

test.each([
  ["after the answer is there", true],
  ["before the answer is there", false],
])("the page says who was faster when the card goes away %s", async (_, answered) => {
  await open(asked(TENTHS));
  const detail = "It was decided on point 7 already. It was taken in, by the coordinator.";
  server.answers.set("/api/points/7/decision", { status: 409, body: { detail } });
  fireEvent.click(page().getByRole("button", { name: "Take the new one" }));
  if (answered) {
    await settle();
    expect(page().getByRole("alert").textContent).toBe(detail);
  }
  await goesOn();
  expect(page().queryByRole("article")).toBeNull();
  expect(said()).toBe(detail);
  expect(page().queryByRole("button", { name: "Undo" })).toBeNull();
});
