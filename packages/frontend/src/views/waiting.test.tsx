import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { App } from "../App";
import type { HeldLine, WaitingForPerson } from "../api/types";
import { FakeServer, aHeldLine, aQuestion, join, settle, tell } from "../live/fakeServer";

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

const IN_A_THREAD = {
  place: 2,
  thread_id: "cars",
  thread: "Count cars",
  project_id: "parking",
  project: "parking",
};
const COMMAND = aQuestion("a", {
  ...IN_A_THREAD,
  agent: "engineer",
  question: null,
  command: {
    step: 3,
    call_id: "call",
    command: "rm -r build \u202e",
    reason: "It deletes.",
  },
});

const HELD = aHeldLine("cars", { thread: "Count cars", held_by: "cars-2", place: 2 });

async function open(...waiting: WaitingForPerson[]) {
  server.gives.set("/api/waiting", waiting);
  window.location.hash = "#/waiting";
  render(<App />);
  await join();
}

function page() {
  return within(screen.getByRole("main"));
}

function entries(): HTMLElement[] {
  return page().queryAllByRole("article");
}

async function press(name: string) {
  fireEvent.click(page().getByRole("button", { name }));
  await settle();
}

test("nothing waits", async () => {
  await open();
  expect(page().getByText("Nothing waits for you.")).toBeTruthy();
});

test("a server that knows no held lines and no memory keeps nobody waiting", async () => {
  server.gives.delete("/api/waiting/lines");
  server.gives.delete("/api/waiting/points");
  await open();
  expect(page().getByText("Nothing waits for you.")).toBeTruthy();
});

test("the filters narrow what waits by its kind and its project", async () => {
  const ofTrains = { project_id: "trains", project: "trains", thread_id: "t", thread: "Rails" };
  await open(COMMAND, aQuestion("b"), aQuestion("c", { ...ofTrains, place: 1 }));
  const said = (name: string) =>
    within(page().getByRole("group", { name }))
      .getAllByRole("button")
      .map((button) => button.textContent);
  expect(said("Kind")).toEqual([
    "All 3",
    "Questions 2",
    "Commands 1",
    "Memory 0",
    "Held lines 0",
  ]);
  expect(said("Project")).toEqual(["All", "parking 1", "trains 1"]);
  await press("Commands 1");
  expect(entries()).toHaveLength(1);
  await press("trains 1");
  expect(entries()).toHaveLength(0);
  expect(page().getByText("Nothing of this kind waits for you.")).toBeTruthy();
  await press("All 3");
  expect(entries()).toHaveLength(1);
  // The last thing of the project is answered. Its filter goes with it.
  server.gives.set("/api/waiting", [COMMAND, aQuestion("b")]);
  await tell({ what: "waiting" });
  expect(entries()).toHaveLength(2);
  expect(page().queryByRole("group", { name: "Project" })).toBeNull();
});

test("a long command says how many lines it has", async () => {
  const of = (lines: number) => {
    const command = { step: 3, call_id: "call", command: "make\n".repeat(lines), reason: "" };
    return aQuestion(`a${String(lines)}`, { question: null, command });
  };
  await open(of(20), of(41));
  const [short, long] = entries();
  expect(short?.textContent).not.toMatch(/lines/);
  expect(long?.querySelector("pre")?.previousSibling?.textContent).toBe(
    "The command has 41 lines.",
  );
});

test("each entry leads to its run", async () => {
  await open(COMMAND, aQuestion("b"));
  const ways = entries().map((entry) =>
    within(entry)
      .getAllByRole("link")
      .map((link) => [link.textContent, link.getAttribute("href")]),
  );
  expect(ways).toEqual([
    [
      ["parking", "#/projects/parking"],
      ["Count cars", "#/threads/cars"],
      ["Run 2", "#/runs/a"],
    ],
    [["Run: task b", "#/runs/b"]],
  ]);
  expect(entries()[0]?.textContent).toContain("rm -r build \\u{202e}");
  expect(entries()[0]?.textContent).toContain("It deletes.");
});

test("a held line stands among the rest by its time and leads to what holds it", async () => {
  server.gives.set("/api/waiting/lines", [{ ...HELD, since: "2026-01-02T03:04:05.5Z" }]);
  await open(aQuestion("b"), { ...COMMAND, since: "2026-01-02T03:04:06Z" });
  expect(entries().map((entry) => entry.getAttribute("aria-label"))).toEqual([
    "A question of dispatcher",
    "The held line of Count cars in parking",
    "A command of engineer",
  ]);
  await press("Held lines 1");
  const [held] = entries();
  if (held === undefined) throw new Error("The entry is missing.");
  expect(entries()).toHaveLength(1);
  expect(within(held).getByRole("heading").textContent).toBe("The thread is held");
  expect(held.textContent).toContain("Run 2 failed, so 1 task waits until the line goes on.");
  const links = within(held).getAllByRole("link");
  expect(links.map((link) => [link.textContent, link.getAttribute("href")])).toEqual([
    ["parking", "#/projects/parking"],
    ["Count cars", "#/threads/cars"],
    ["Run 2", "#/runs/cars-2"],
  ]);
});

test.each<[string, Partial<HeldLine>, string]>([
  [
    "a run that was stopped",
    { state: "stopped", in_line: 3 },
    "Run 2 was stopped, so 3 tasks wait until the line goes on.",
  ],
  [
    "a run of the coordinator that failed",
    { kind: "console", thread: "Console" },
    "The console is heldRun 2 failed, so 1 run waits until the line goes on.",
  ],
  [
    "too many runs without a text of a person",
    { kind: "console", held_for: "notices", state: "finished", place: 12, in_line: 2 },
    "the last time in Run 12. So 2 runs wait. It goes on when you write to it or let" +
      " the line go on.",
  ],
])("a held line says why: %s", async (_, changes, said) => {
  server.gives.set("/api/waiting/lines", [{ ...HELD, ...changes }]);
  await open();
  expect(entries()[0]?.textContent).toContain(said);
});

test("a person lets a held line go on", async () => {
  server.gives.set("/api/waiting/lines", [HELD]);
  await open();
  const button = () =>
    page().getByRole<HTMLButtonElement>("button", { name: "Let the line go on" });
  const detail = "The project is archived.";
  server.answers.set("/api/threads/cars/go-on", { status: 409, body: { detail } });
  await press("Let the line go on");
  expect(page().getByRole("alert").textContent).toBe(detail);
  expect(button().disabled).toBe(false);

  server.answers.delete("/api/threads/cars/go-on");
  await press("Let the line go on");
  expect(server.sent.map((one) => [one.method, one.path])).toEqual([
    ["POST", "/api/threads/cars/go-on"],
    ["POST", "/api/threads/cars/go-on"],
  ]);
  expect(page().queryByRole("alert")).toBeNull();
  // Nobody lets it go on twice while the entry is still there.
  expect(button().disabled).toBe(true);
  server.gives.set("/api/waiting/lines", []);
  await tell({ what: "waiting" });
  expect(page().getByText("Nothing waits for you.")).toBeTruthy();
});

test.each([
  ["Allow", "allow"],
  ["Refuse", "refuse"],
])("a command is decided on with %s", async (button, verdict) => {
  await open(COMMAND);
  await press(button);
  expect(server.sent).toEqual([
    {
      method: "POST",
      path: "/api/agents/agent%20of%20a/verdict",
      body: { step: 3, call_id: "call", verdict },
    },
  ]);
  // Nobody decides twice while the entry is still there.
  expect(page().getByRole<HTMLButtonElement>("button", { name: button }).disabled).toBe(
    true,
  );
  server.gives.set("/api/waiting", []);
  await tell({ what: "waiting" });
  expect(entries()).toHaveLength(0);
});

test("a question is answered while another one arrives", async () => {
  await open(aQuestion("b"));
  const field = page().getByLabelText<HTMLTextAreaElement>("Answer");
  fireEvent.change(field, { target: { value: "The first." } });
  server.gives.set("/api/waiting", [aQuestion("b"), COMMAND, aQuestion("c")]);
  await tell({ what: "waiting" });
  expect(entries()).toHaveLength(3);
  // What was written stays.
  expect(field.value).toBe("The first.");
  const [first] = entries();
  if (first === undefined) throw new Error("The entry is missing.");
  fireEvent.click(within(first).getByRole("button", { name: "Send the answer" }));
  await settle();
  expect(server.sent.map((one) => one.body)).toEqual([{ answer: "The first." }]);
});

test("an answer that is refused says why and stays", async () => {
  await open(aQuestion("b", { agent_id: "b" }));
  const detail = "The agent has no question.";
  server.answers.set("/api/agents/b/answer", { status: 409, body: { detail } });
  fireEvent.change(page().getByLabelText("Answer"), { target: { value: "One." } });
  await press("Send the answer");
  expect(page().getByRole("alert").textContent).toContain(detail);
  expect(page().getByLabelText<HTMLTextAreaElement>("Answer").value).toBe("One.");
});
