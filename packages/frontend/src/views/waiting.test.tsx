import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { App } from "../App";
import type {
  HeldLine,
  ResultNotThere,
  ResultToConfirm,
  WaitingForPerson,
} from "../api/types";
import {
  FakeServer,
  aCheckedResult,
  aHeldLine,
  aMissingResult,
  aProject,
  aQuestion,
  aWaitingPause,
  join,
  settle,
  tell,
} from "../live/fakeServer";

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

test("a list of what waits that cannot be loaded is said beside the others", async () => {
  server.gives.delete("/api/waiting/lines");
  await open(COMMAND);
  expect(page().getByRole("alert").textContent).toBe(
    "This could not be loaded. Load the page again.",
  );
  expect(page().getByRole("article")).toBeTruthy();
  expect(page().queryByText("The list is loading.")).toBeNull();
  expect(page().queryByText("Nothing waits for you.")).toBeNull();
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
    "Pauses 0",
    "Results 0",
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
    [["Run 1", "#/runs/b"]],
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

test("a result that the coordinator checked leads to what it says of it", async () => {
  server.gives.set("/api/waiting/results", [aCheckedResult("cars", { thread: "Count cars" })]);
  await open({ ...COMMAND, since: "2026-01-02T03:04:04Z" });
  await press("Results 1");
  const [entry] = entries();
  if (entry === undefined) throw new Error("The entry is missing.");
  expect(entry.getAttribute("aria-label")).toBe("The result of Count cars in parking");
  expect(within(entry).getByRole("heading").textContent).toBe(
    "The coordinator checked this result",
  );
  const links = within(entry).getAllByRole("link");
  expect(links.map((link) => [link.textContent, link.getAttribute("href")])).toEqual([
    ["parking", "#/projects/parking"],
    ["Count cars", "#/threads/cars"],
    ["the answer of its run", "#/runs/console-1"],
  ]);
});

const ON_ITS_BRANCH =
  "The work stays on the branch of the thread. New threads do not start with it.";

test.each<[string, Partial<ResultToConfirm>, string, string]>([
  [
    "the work goes to the Git server",
    {},
    "The work is pushed to Forgejo with a request to merge.",
    ON_ITS_BRANCH,
  ],
  [
    "the start of the project moves",
    { git_server: null },
    "The work comes into the start of the project. New threads then start with it.",
    ON_ITS_BRANCH,
  ],
  [
    "no work goes anywhere",
    { moves_work: false },
    "The result is confirmed. No work is moved.",
    "The result is not confirmed.",
  ],
])("both decisions on a checked result say what follows: %s", async (_, fields, take, close) => {
  server.gives.set("/api/waiting/results", [aCheckedResult("cars", fields)]);
  await open();
  const hintOf = (name: string) =>
    document.getElementById(
      page().getByRole("button", { name }).getAttribute("aria-describedby") ?? "",
    )?.textContent;
  expect(hintOf("Take the result")).toBe(take);
  expect(hintOf("Close without the result")).toBe(close);
});

test.each([
  ["Take the result", true],
  ["Close without the result", false],
])("a person decides on a checked result with: %s", async (name, take) => {
  server.gives.set("/api/waiting/results", [aCheckedResult("cars")]);
  await open();
  const path = "/api/threads/cars/close";
  const detail = "A run of the thread works or waits.";
  server.answers.set(path, { status: 409, body: { detail } });
  await press(name);
  expect(page().getByRole("alert").textContent).toBe(detail);
  server.answers.delete(path);
  server.sent.length = 0;
  await press(name);
  expect(server.sent).toEqual([{ method: "POST", path, body: { take_result: take } }]);
  // Nobody decides twice while the entry is still there.
  const buttons = page().getAllByRole<HTMLButtonElement>("button", { name: /the result$/ });
  expect(buttons.map((one) => one.disabled)).toEqual([true, true]);
  server.gives.set("/api/waiting/results", []);
  await tell({ what: "waiting" });
  expect(entries()).toHaveLength(0);
});

test("a result that did not arrive says why, and a person asks for it again", async () => {
  const missing = aMissingResult("cars", {
    thread: "Count cars",
    reason: "remote_silent",
    said: "git.example.org did not answer.",
  });
  server.gives.set("/api/waiting/results", [missing]);
  await open({ ...COMMAND, since: "2026-01-02T03:04:04Z" });
  await press("Results 1");
  const [entry] = entries();
  if (entry === undefined) throw new Error("The entry is missing.");
  expect(entry.getAttribute("aria-label")).toBe("The result of Count cars in parking");
  expect(within(entry).getByRole("heading").textContent).toBe(
    "Nobody knows whether the result arrived",
  );
  expect(entry.textContent).toContain("The Git server did not answer.");
  expect(entry.textContent).toContain("git.example.org did not answer.");
  expect(entry.textContent).toContain("The work is pushed to Forgejo with a request to merge.");
  const links = within(entry).getAllByRole("link");
  expect(links.map((link) => [link.textContent, link.getAttribute("href")])).toEqual([
    ["parking", "#/projects/parking"],
    ["Count cars", "#/threads/cars"],
  ]);

  const button = () => page().getByRole<HTMLButtonElement>("button", { name: "Try again" });
  const path = "/api/threads/cars/bring-in";
  const detail = "The project is archived.";
  server.answers.set(path, { status: 409, body: { detail } });
  await press("Try again");
  expect(page().getByRole("alert").textContent).toBe(detail);
  server.answers.delete(path);
  await press("Try again");
  expect(server.sent.map((one) => [one.method, one.path])).toEqual([
    ["POST", path],
    ["POST", path],
  ]);
  // Nobody asks twice while the entry is still there.
  expect(button().disabled).toBe(true);
  // It did not arrive once more. That is another entry, with a button of its own.
  server.gives.set("/api/waiting/results", [{ ...missing, since: "2026-01-02T03:05:05Z" }]);
  await tell({ what: "waiting" });
  expect(button().disabled).toBe(false);
  server.gives.set("/api/waiting/results", []);
  await tell({ what: "waiting" });
  expect(entries()).toHaveLength(0);
});

test.each<[string, Partial<ResultNotThere>, string, string]>([
  ["the Git server shows none", {}, "shows no request to merge", "Try again"],
  [
    "it was taken before the server was named",
    { reason: "confirmed_before" },
    "taken before the project named this Git server",
    "Take it to the Git server",
  ],
  [
    "it stayed out before the server was named",
    { result_state: "beside", reason: "no_agent" },
    "no agent that brings both together",
    "Take it to the Git server",
  ],
  [
    "somebody works in the folder",
    { result_state: "in_use", reason: null, git_server: null },
    "Someone works in the folder of the repository",
    "Ask again",
  ],
  [
    "no worker could do it",
    { result_state: "failed", reason: null, git_server: null },
    "A worker tried three times",
    "Ask again",
  ],
  [
    "the project has no Git server any more",
    { git_server: null },
    "did not go to the Git server",
    "Bring it in",
  ],
])("a result that did not arrive has a way in: %s", async (_, changes, why, button) => {
  server.gives.set("/api/waiting/results", [aMissingResult("cars", changes)]);
  await open();
  const [entry] = entries();
  expect(entry?.textContent).toContain("The result did not arrive");
  expect(entry?.textContent).toContain(why);
  expect(page().getByRole("button", { name: button })).toBeTruthy();
});

test.each([
  [aMissingResult("cars"), "Nothing more goes to the Git server."],
  [
    aMissingResult("cars", { result_state: "in_use", reason: null, git_server: null }),
    "New threads do not start with it.",
  ],
])("a result that did not arrive is left on its branch", async (missing, follows) => {
  server.gives.set("/api/waiting/results", [missing]);
  await open();
  const button = (name: string) => page().getByRole<HTMLButtonElement>("button", { name });
  const leave = "Leave it on its branch";
  const hint = button(leave).getAttribute("aria-describedby") ?? "";
  expect(document.getElementById(hint)?.textContent).toContain(follows);
  await press(leave);
  const path = "/api/threads/cars/leave-result";
  expect(server.sent).toEqual([{ method: "POST", path, body: undefined }]);
  // Nobody asks for it once more while the entry is still there.
  const other = missing.git_server === null ? "Ask again" : "Try again";
  expect([button(leave).disabled, button(other).disabled]).toEqual([true, true]);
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

const SPENT = aWaitingPause("a", { ...IN_A_THREAD, agent_id: "one" });

test.each([
  ["money", "The money for the model is used up."],
  ["key", "The key for the model was refused."],
  ["model", "The name of the model is not known, or the key may not use this model."],
] as const)("a pause for the reason %s says what a person has to do", async (reason, why) => {
  server.gives.set("/api/waiting/pauses", [{ ...SPENT, pause_reason: reason }]);
  await open();
  const entry = within(page().getByRole("article", { name: "The pause of reader" }));
  expect(entry.getByRole("heading").textContent).toBe(why);
  expect(entry.getByText(/then let the work go on\.$/)).toBeTruthy();
  expect(entry.getAllByRole("link").map((link) => link.getAttribute("href"))).toEqual([
    "#/projects/parking",
    "#/threads/cars",
    "#/runs/a",
  ]);
  expect(page().getByRole("button", { name: "Pauses 1" })).toBeTruthy();
  // One agent alone needs no button for all.
  expect(page().queryByRole("button", { name: /^Let all/ })).toBeNull();
});

test("a person lets a paused agent go on, also when another one was faster", async () => {
  server.gives.set("/api/waiting/pauses", [SPENT]);
  await open();
  const path = "/api/agents/one/go-on";
  server.answers.set(path, { status: 409, body: { detail: "It is not paused any more." } });
  await press("Let it go on");
  expect(server.sent).toEqual([{ method: "POST", path, body: undefined }]);
  expect(page().queryByRole("alert")).toBeNull();
  server.gives.set("/api/waiting/pauses", []);
  await tell({ what: "waiting" });
  expect(page().getByText("Nothing waits for you.")).toBeTruthy();
});

test("one button lets every agent go on that is paused for the same reason", async () => {
  server.gives.set("/api/waiting/pauses", [
    SPENT,
    aWaitingPause("b", { agent_id: "two" }),
    aWaitingPause("c", { agent_id: "three", pause_reason: "key" }),
  ]);
  await open();
  expect(entries()).toHaveLength(3);
  const all = page().getAllByRole("button", { name: /^Let all/ });
  expect(all.map((button) => button.textContent)).toEqual(["Let all 2 go on"]);
  await press("Let all 2 go on");
  const body = { reason: "money" };
  expect(server.sent).toEqual([{ method: "POST", path: "/api/agents/go-on", body }]);
});

/** Two projects of one name. The second one is in the archive and belongs to another user. */
function giveTwoOfOneName() {
  const own = aProject("cars", { owner: { id: "reader", name: "Reader" } });
  const other = aProject("cars-of-bo", {
    name: "cars",
    owner: { id: "u2", name: "Bo" },
    archived_at: "2026-01-03T03:04:05Z",
  });
  server.gives.set("/api/projects", [own]);
  server.gives.set("/api/projects?archived=true", [own, other]);
}

test("the filter says whose a project is when it is not the own one", async () => {
  giveTwoOfOneName();
  await open(
    aQuestion("a", { project_id: "cars", project: "cars" }),
    aQuestion("b", { project_id: "cars-of-bo", project: "cars" }),
  );
  const filter = within(page().getByRole("group", { name: "Project" }));
  expect(filter.getAllByRole("button").map((button) => button.textContent)).toEqual([
    "All",
    "cars 1",
    "cars, of Bo 1",
  ]);
});
