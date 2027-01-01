import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { App } from "../App";
import type { Agent, Point, RunOfThread, Thread } from "../api/types";
import {
  FakeServer,
  aCheckedResult,
  aFile,
  aMissingResult,
  aPoint,
  aPointPage,
  aProject,
  aQuestion,
  aRunOf,
  aThread,
  anAgent,
  join,
  settle,
  tell,
} from "../live/fakeServer";
import { FakeSocket } from "../live/fakeSocket";

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
  server.gives.set(
    "/api/projects/parking",
    aProject("parking", { repository: "Parking" }),
  );
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

function give(runs: RunOfThread[], thread: Partial<Thread> = {}) {
  server.gives.set("/api/threads/cars", aThread("cars", thread));
  server.gives.set("/api/threads/cars/runs", runs);
}

async function open(runs: RunOfThread[], thread: Partial<Thread> = {}) {
  give(runs, thread);
  window.location.hash = "#/threads/cars";
  render(<App />);
  await join();
}

function page() {
  return within(screen.getByRole("main"));
}

function turn(place: number) {
  return within(page().getByRole("article", { name: `Run ${String(place)}` }));
}

function nextTask() {
  return page().getByLabelText<HTMLTextAreaElement>("The next task");
}

async function press(name: string, where = page()) {
  fireEvent.click(where.getByRole("button", { name }));
  await settle();
}

const FIRST = aRunOf("cars", 1, {
  state: "finished",
  answer: "There are **nine** cars.",
  start_branch: "main",
  start_commit: "1111111aaaa",
  branch: "officina/first/agent",
  commit: "2222222bbbb",
});

test("the runs stand in their order with state, answer and branch", async () => {
  await open([
    FIRST,
    aRunOf("cars", 2, { state: "running" }),
    aRunOf("cars", 3, { state: "waiting" }),
  ]);
  const turns = page().getAllByRole("article");
  expect(turns.map((one) => one.querySelector(".chip")?.textContent)).toEqual([
    "finished",
    "running",
    "in line",
  ]);
  expect(turns[0]?.textContent).toContain("task cars-1");
  expect(turns[0]?.querySelector(".answer")?.textContent).toBe("There are nine cars.");
  expect(turn(1).getByText("nine").tagName).toBe("STRONG");
  expect(turn(1).getByText("officina/first/agent")).toBeTruthy();
  expect(turn(1).getByText("2222222").title).toBe("2222222bbbb");
  expect(turn(1).getByRole("link", { name: "Run 1" }).getAttribute("href")).toBe(
    "#/runs/cars-1",
  );
  const path = page().getByRole("navigation", { name: "Path" });
  expect(path.textContent).toBe("Overview / parking / Threads / thread cars");
  const ways = within(path)
    .getAllByRole("link")
    .map((link) => link.getAttribute("href"));
  expect(ways).toEqual(["#/overview", "#/projects/parking", "#/projects/parking/threads"]);
  // Each run stands beside the history too, with its state.
  const beside = within(page().getByRole("region", { name: "Runs" }));
  expect(beside.getAllByRole("link").map((row) => row.textContent)).toEqual([
    "Run 1finished",
    "Run 2running",
    "Run 3in line",
  ]);
});

test("the oldest runs of a long thread are shown when a person asks", async () => {
  const some = (count: number) =>
    Array.from({ length: count }, (_, at) => aRunOf("cars", at + 1, { state: "finished" }));
  const rest = () =>
    page().queryByRole("button", { name: "Show more" })?.parentElement?.textContent;
  const names = () =>
    page()
      .getAllByRole("article")
      .map((one) => one.getAttribute("aria-label"));
  await open(some(45));
  expect(rest()).toBe("20 of 45Show more");
  expect(names().at(0)).toBe("Run 26");
  expect(names().at(-1)).toBe("Run 45");
  // All of them stand beside the history, and each leads to its page.
  const beside = within(page().getByRole("region", { name: "Runs" }));
  expect(beside.getAllByRole("link")).toHaveLength(45);
  await press("Show more");
  expect(rest()).toBe("40 of 45Show more");
  // A new run takes none away.
  give(some(46));
  await tell({ what: "run", run_id: "cars-46", thread_id: "cars", project_id: "parking" });
  expect(rest()).toBe("41 of 46Show more");
  expect(names().at(0)).toBe("Run 6");
  await press("Show more");
  expect(names()).toHaveLength(46);
  expect(rest()).toBeUndefined();
});

test("the card at the side shows branch, last commit and start", async () => {
  const branch = "officina/parking/cars";
  const second = aRunOf("cars", 2, { state: "failed", start_commit: "2222222bbbb" });
  await open([FIRST, second], { branch });
  const work = page().getByRole("region", { name: "Work of the thread" });
  const facts = within(work)
    .getAllByRole("definition")
    .map((fact) => fact.textContent.trim());
  expect(facts).toEqual([branch, "2222222", "main 1111111"]);
  expect(within(work).getByRole("button", { name: "Copy the name of the branch" })).toBeTruthy();
  expect(within(work).getByText(/Nothing is pushed/)).toBeTruthy();
  // The branch of the thread stands once, beside the runs. A run names its commit.
  expect(turn(1).getByText(/^Left its work/).textContent).toBe(
    "Left its work in officina/first/agent at the commit 2222222",
  );
});

test("a thread without a repository has no branch", async () => {
  server.gives.set("/api/projects/parking", aProject("parking"));
  await open([]);
  expect(page().getByText(/work on text alone/)).toBeTruthy();
  expect(page().queryByRole("region", { name: "Work of the thread" })).toBeNull();
});

test("a task is entered and shows up", async () => {
  await open([FIRST]);
  fireEvent.change(nextTask(), { target: { value: "Count again." } });
  await press("Add the task");
  expect(server.sent).toEqual([
    {
      method: "POST",
      path: "/api/threads/cars/runs",
      body: { task: "Count again.", let_line_go_on: false },
    },
  ]);
  expect(nextTask().value).toBe("");
  give([FIRST, aRunOf("cars", 2)]);
  await tell({ what: "run", run_id: "cars-2", thread_id: "cars" });
  expect(page().getAllByRole("article")).toHaveLength(2);
});

test("a task that is refused stays in the field", async () => {
  await open([]);
  const detail = "The thread is closed.";
  server.answers.set("/api/threads/cars/runs", { status: 409, body: { detail } });
  fireEvent.change(nextTask(), { target: { value: "Count." } });
  await press("Add the task");
  expect(page().getByRole("alert").textContent).toBe(detail);
  expect(nextTask().value).toBe("Count.");
});

test("a thread and a task of the coordinator say so", async () => {
  await open([aRunOf("cars", 1, { entered_by: "coordinator" })], {
    opened_by: "coordinator",
  });
  expect(page().getByText("The coordinator opened it.")).toBeTruthy();
  expect(page().getByText(/^Task 1 from the coordinator/)).toBeTruthy();
});

test("a long task shows its first lines and opens in place", async () => {
  const lines = Array.from({ length: 12 }, (_, at) => `${String(at + 1)}. Count a car.`);
  await open([
    aRunOf("cars", 1, { state: "finished", task: "Count the cars." }),
    aRunOf("cars", 2, {
      state: "running",
      entered_by: "coordinator",
      task: lines.join("\n"),
    }),
  ]);
  expect(turn(1).queryByRole("group")).toBeNull();
  const task = turn(2).getByRole<HTMLDetailsElement>("group");
  expect(task.open).toBe(false);
  expect(task.querySelector("summary")?.textContent).toBe("The whole task, 12 lines");
  expect(task.querySelector(".folded")?.textContent).toBe(lines.join("\n"));
  expect(turn(2).getByText(/^Task 2 from the coordinator/)).toBeTruthy();
});

test("a run that waits can be taken out", async () => {
  await open([aRunOf("cars", 1), aRunOf("cars", 2, { state: "waiting" })]);
  await press("Take out run 2");
  expect(server.sent.map((one) => one.path)).toEqual(["/api/runs/cars-2/take-out"]);
});

const HELD = [
  aRunOf("cars", 1, { state: "failed" }),
  aRunOf("cars", 2, { state: "stopped" }),
  aRunOf("cars", 3, { state: "waiting" }),
];

test("a held line says why and can go on", async () => {
  await open(HELD, { held_by: "cars-1" });
  expect(page().getByText(/^Run 1 failed\. The line is held.* 1 in line\.$/)).toBeTruthy();
  await press("Let the line go on");
  expect(server.sent.map((one) => one.path)).toEqual(["/api/threads/cars/go-on"]);
  give(HELD);
  await tell({ what: "thread", thread_id: "cars" });
  expect(page().queryByText(/The line is held/)).toBeNull();
});

test.each([
  ["Add it to wait", false],
  ["Add it and let the line go on", true],
])("at a held line a person picks: %s", async (button, goesOn) => {
  await open(HELD, { held_by: "cars-1" });
  fireEvent.change(nextTask(), { target: { value: "Count." } });
  await press(button);
  expect(server.sent.map((one) => one.body)).toEqual([
    { task: "Count.", let_line_go_on: goesOn },
  ]);
});

test("a run that failed says why", async () => {
  const failure = {
    error: "CopyError",
    message: "This worker has no repository with the name cars.",
  };
  await open([FIRST, aRunOf("cars", 2, { state: "failed", failure })]);
  expect(turn(2).getByText("The agent failed with CopyError")).toBeTruthy();
  expect(turn(2).getByText(failure.message)).toBeTruthy();
  expect(turn(1).queryByText(/The agent failed/)).toBeNull();
});

test("a message that came too late is offered as the next task", async () => {
  await open([{ ...FIRST, messages_not_taken: ["Use euros."] }]);
  expect(turn(1).getByText("Use euros.")).toBeTruthy();
  await press("Use it as the next task");
  expect(nextTask().value).toBe("Use euros.");
  expect(server.sent).toEqual([]);
});

test("a message that came too late goes below the next task that a person began", async () => {
  await open([{ ...FIRST, messages_not_taken: ["Use euros."] }]);
  fireEvent.change(nextTask(), { target: { value: "Sort them too.\n" } });
  await press("Use it as the next task");
  expect(nextTask().value).toBe("Sort them too.\n\nUse euros.");
  expect(server.sent).toEqual([]);
});

test("a closed thread offers no next task for a message that came too late", async () => {
  await open([{ ...FIRST, messages_not_taken: ["Use euros."] }], { state: "closed" });
  expect(turn(1).getByText("Use euros.")).toBeTruthy();
  expect(page().queryByRole("button", { name: "Use it as the next task" })).toBeNull();
});

test("a thread can be closed and then takes no task", async () => {
  await open([FIRST]);
  await press("Close the thread");
  // The button asks first. Nothing is sent by it.
  expect(server.sent).toEqual([]);
  await press("Close without the result");
  expect(server.sent).toEqual([
    { method: "POST", path: "/api/threads/cars/close", body: { take_result: false } },
  ]);
  give([FIRST], { state: "closed" });
  await tell({ what: "thread", thread_id: "cars" });
  expect(page().queryByLabelText("The next task")).toBeNull();
  expect(page().getByText(/takes no more tasks/)).toBeTruthy();
});

test("a closed thread can be opened again and then takes a task", async () => {
  await open([FIRST], { state: "closed" });
  expect(hintOf("Open it again")).toMatch(/^It takes further tasks then\./);
  await press("Open it again");
  expect(server.sent).toEqual([
    { method: "POST", path: "/api/threads/cars/reopen", body: undefined },
  ]);
  give([FIRST]);
  await tell({ what: "thread", thread_id: "cars" });
  expect(nextTask()).toBeTruthy();
  expect(page().queryByRole("button", { name: "Open it again" })).toBeNull();
  expect(page().getByRole("button", { name: "Close the thread" })).toBeTruthy();
});

test("a thread is not opened again in the archive, and the server says why it cannot be", async () => {
  const detail = "The result of the thread is on its way.";
  server.answers.set("/api/threads/cars/reopen", { status: 409, body: { detail } });
  // Somebody took the result on another page, and this one does not know it yet.
  await open([FIRST], { state: "closed" });
  await press("Open it again");
  expect(page().getByRole("alert").textContent).toBe(detail);

  cleanup();
  const archived = aProject("parking", { archived_at: "2026-01-03T03:04:05Z" });
  server.gives.set("/api/projects/parking", archived);
  await open([FIRST], { state: "closed" });
  expect(page().getByText(/takes no more tasks\.$/)).toBeTruthy();
  expect(page().queryByRole("button", { name: "Open it again" })).toBeNull();
});

test("a run that asks a person says so", async () => {
  server.gives.set("/api/waiting", [aQuestion("cars-1", { thread_id: "cars" })]);
  await open([aRunOf("cars", 1, { state: "running" })]);
  expect(turn(1).getByText("asks")).toBeTruthy();
});

test("what waits in the thread is answered on its page", async () => {
  server.gives.set("/api/waiting", [
    aQuestion("cars-1", { thread_id: "cars", place: 1, project_id: "parking" }),
    aQuestion("other-1", { thread_id: "other" }),
  ]);
  await open([aRunOf("cars", 1, { state: "running" })]);
  const waiting = within(page().getByRole("region", { name: "Waiting for you" }));
  expect(waiting.getAllByRole("article")).toHaveLength(1);
  // On the page of the thread the way to the question is its run alone.
  expect(waiting.getAllByRole("link").map((link) => link.textContent)).toEqual(["Run 1"]);
  fireEvent.change(waiting.getByLabelText("Answer"), { target: { value: "Both." } });
  fireEvent.click(waiting.getByRole("button", { name: "Send the answer" }));
  await settle();
  expect(server.sent.map((one) => one.path)).toEqual([
    "/api/agents/agent%20of%20cars-1/answer",
  ]);
});

test("a result that the coordinator checked is decided on at its thread", async () => {
  const list = "/api/waiting/results?project=parking";
  server.gives.set(list, [aCheckedResult("other"), aCheckedResult("cars")]);
  const checked = { checked_at: "2026-01-02T03:04:05Z", checked_in: "console-1" };
  await open([FIRST], checked);
  const head = page().getByRole("heading", { level: 1 }).closest("header");
  expect(head?.querySelector(".chip")?.textContent).toBe("to confirm");
  const waiting = within(page().getByRole("region", { name: "Waiting for you" }));
  expect(waiting.getAllByRole("article")).toHaveLength(1);
  // The page is that of the thread, so the way leads to the run of the coordinator alone.
  const links = waiting.getAllByRole("link");
  expect(links.map((link) => [link.textContent, link.getAttribute("href")])).toEqual([
    ["the answer of its run", "#/runs/console-1"],
  ]);
  // Instead of a decision the thread can get a further task.
  expect(nextTask()).toBeTruthy();
  await press("Take the result", waiting);
  expect(server.sent).toEqual([
    { method: "POST", path: "/api/threads/cars/close", body: { take_result: true } },
  ]);
  server.gives.set(list, [aCheckedResult("other")]);
  give([FIRST], { ...checked, state: "closed" });
  await tell({ what: "waiting" });
  await tell({ what: "thread", thread_id: "cars" });
  expect(page().queryByRole("region", { name: "Waiting for you" })).toBeNull();
  // That it was checked before says nothing of a closed thread.
  expect(head?.querySelector(".chip")?.textContent).toBe("closed");
});

test("a result that did not arrive is asked for beside the runs of its thread", async () => {
  const missing = aMissingResult("cars");
  server.gives.set("/api/waiting/results?project=parking", [missing]);
  await open([FIRST], { state: "closed" });
  expect(page().queryByRole("region", { name: "Waiting for you" })).toBeNull();
});

test("a run on the branch of the thread names its commit alone", async () => {
  const branch = "officina/parking/cars";
  await open([{ ...FIRST, branch }], { branch });
  expect(turn(1).getByText(/^Left its work/).textContent).toBe(
    "Left its work at the commit 2222222",
  );
});

test("a thread of an archived project takes no task", async () => {
  const archived = aProject("parking", { archived_at: "2026-01-03T03:04:05Z" });
  server.gives.set("/api/projects/parking", archived);
  await open([FIRST]);
  expect(page().queryByLabelText("The next task")).toBeNull();
  expect(page().getByText("The project is archived. It takes no task.")).toBeTruthy();
});

test("the result of a thread is not taken in an archived project", async () => {
  const archived = aProject("parking", { archived_at: "2026-01-03T03:04:05Z" });
  server.gives.set("/api/projects/parking", archived);
  await open([FIRST]);
  await press("Close the thread");
  const take = page().getByRole<HTMLButtonElement>("button", { name: "Take the result" });
  expect(take.disabled).toBe(true);
  const hint = document.getElementById(take.getAttribute("aria-describedby") ?? "");
  expect(hint?.textContent).toBe(
    "The project is archived. Take it back in its settings first.",
  );
  // The thread can be closed all the same.
  await press("Close without the result");
  expect(server.sent.map((one) => one.body)).toEqual([{ take_result: false }]);
});

test("a result that the server does not take says why", async () => {
  // Somebody archives the project while the page is open.
  const detail = "The project is archived. It takes no task.";
  server.answers.set("/api/threads/cars/close", { status: 409, body: { detail } });
  await open([FIRST]);
  await press("Close the thread");
  await press("Take the result");
  expect(page().getByRole("alert").textContent).toBe(detail);
});

test("a thread that the server does not know is said", async () => {
  window.location.hash = "#/threads/other";
  render(<App />);
  await join();
  expect(page().getByRole("alert").textContent).toContain("no thread with this id");
});

function change(...agents: Agent[]) {
  act(() => {
    const socket = FakeSocket.to("/api/live/runs/cars-1?after=0");
    for (const agent of agents) socket.send({ kind: "agent_changed", agent });
  });
}

test("a message goes to the agent that is at work", async () => {
  await open([aRunOf("cars", 1, { state: "running" })]);
  expect(page().queryByLabelText(/Message to/)).toBeNull();
  change(anAgent("root", null, { state: "waiting" }), anAgent("one", "root"));
  const field = page().getByLabelText<HTMLInputElement>("Message to 2 reader");
  expect(page().getByText(/before its next request/)).toBeTruthy();
  fireEvent.change(field, { target: { value: "Use euros." } });
  await press("Send");
  expect(server.sent).toEqual([
    {
      method: "POST",
      path: "/api/agents/one/messages",
      body: { text: "Use euros." },
    },
  ]);
  expect(field.value).toBe("");
});

test("with several at work the person picks one", async () => {
  await open([aRunOf("cars", 1, { state: "running" })]);
  change(
    anAgent("root", null, { state: "waiting" }),
    anAgent("one", "root"),
    anAgent("two", "root", { state: "waiting", question: "Which?" }),
  );
  fireEvent.change(page().getByLabelText("Agent"), { target: { value: "two" } });
  expect(page().getByLabelText("Message to 3 reader")).toBeTruthy();
  expect(page().getByText(/together with the answer/)).toBeTruthy();
  // The one that was picked ends.
  change(anAgent("two", "root", { state: "finished" }));
  expect(page().getByLabelText("Message to 2 reader")).toBeTruthy();
  expect(page().queryByLabelText("Agent")).toBeNull();
});

test("a run shows the files that its agents saved as cards with a download", async () => {
  const ofRun = { run_id: "cars-1", thread_id: "cars", thread: "Count cars" };
  const saved = [
    aFile("fees.zip", { version: 2, size: 48_600, kind: "application/zip", ...ofRun }),
    aFile("offer.pdf", { size: 999, kind: "application/pdf", ...ofRun }),
  ];
  await open([
    aRunOf("cars", 1, { state: "finished", answer: "Done.", files: saved }),
    aRunOf("cars", 2, { state: "running" }),
  ]);
  const first = within(page().getByRole("group", { name: "Files of run 1" }));
  // The page is that of the thread, so no card names it.
  expect(first.getAllByRole("listitem").map((one) => one.textContent)).toEqual([
    "ZIPfees.zipZIP archive, 49 kB, version 2Download",
    "PDFoffer.pdfPDF, 999 bytesDownload",
  ]);
  const [fees, offer] = first.getAllByRole("link");
  expect(fees?.getAttribute("href")).toBe(
    "/api/projects/parking/files/fees.zip/content?version=2",
  );
  expect(offer?.getAttribute("href")).toBe(
    "/api/projects/parking/files/offer.pdf/content?version=1",
  );
  // A run that saved nothing says nothing about files.
  expect(page().queryByRole("group", { name: "Files of run 2" })).toBeNull();

  // A file that an agent saves arrives as a change of the project.
  server.gives.set("/api/threads/cars/runs", [
    aRunOf("cars", 1, { state: "finished", answer: "Done.", files: saved }),
    aRunOf("cars", 2, { state: "running", files: [aFile("table.zip", { kind: "application/zip" })] }),
  ]);
  await tell({ what: "project", project_id: "parking" });
  expect(page().getByRole("group", { name: "Files of run 2" }).textContent).toBe(
    "ZIPtable.zipZIP archive, 2.3 kBDownload",
  );
});

test("the files of a run are no download when they lie on a disk", async () => {
  server.gives.set("/api/projects/parking", aProject("parking", { files_at: "disk" }));
  await open([aRunOf("cars", 1, { state: "finished", files: [aFile("fees.csv")] })]);
  const files = page().getByRole("group", { name: "Files of run 1" });
  expect(files.textContent).toBe("CSVfees.csvCSV table, 2.3 kB, on the disk of the project");
  expect(files.querySelector("a")).toBeNull();
});

test("a run of a server that knows no files shows none", async () => {
  const run = aRunOf("cars", 1, { state: "finished", answer: "Done." });
  delete run.files;
  await open([run]);
  expect(page().queryByRole("group", { name: "Files of run 1" })).toBeNull();
});

function giveMoving(changes: Parameters<typeof aProject>[1] = {}) {
  server.gives.set(
    "/api/projects/parking",
    aProject("parking", { repository: "Parking", moves_start: true, ...changes }),
  );
}

test("closing a thread asks whether its result is taken", async () => {
  giveMoving();
  await open([FIRST]);
  expect(page().queryByRole("article", { name: "Close the thread" })).toBeNull();
  await press("Close the thread");
  const asked = within(page().getByRole("article", { name: "Close the thread" }));
  expect(asked.getByText("Is the result of this thread taken?")).toBeTruthy();
  expect(asked.getByText(/comes into the start of the project/)).toBeTruthy();
  // Neither choice is the one that a form would send by itself.
  const [take, giveUp] = asked.getAllByRole("button");
  expect([take?.textContent, giveUp?.textContent]).toEqual([
    "Take the result",
    "Close without the result",
  ]);
  expect([take?.getAttribute("type"), giveUp?.getAttribute("type")]).toEqual([
    "button",
    "button",
  ]);
  expect([take?.className, giveUp?.className]).toEqual(["btn", "btn"]);
  expect(asked.getByRole("button", { name: "Take the result" })).not.toBe(
    document.activeElement,
  );

  // The question has the focus, so a screen reader says it.
  const question = page().getByRole("article", { name: "Close the thread" });
  expect(document.activeElement).toBe(question);

  // The thread can stay open.
  await press("Do not close");
  expect(page().queryByRole("article", { name: "Close the thread" })).toBeNull();
  await press("Close the thread");
  fireEvent.keyDown(page().getByRole("button", { name: "Take the result" }), {
    key: "Escape",
  });
  expect(page().queryByRole("article", { name: "Close the thread" })).toBeNull();
  expect(server.sent).toEqual([]);

  await press("Close the thread");
  await press("Take the result");
  expect(server.sent).toEqual([
    { method: "POST", path: "/api/threads/cars/close", body: { take_result: true } },
  ]);
  give([FIRST], {
    state: "closed",
    result: { state: "waiting", taken: true, commit: null, start_branch: null },
  });
  await tell({ what: "thread", thread_id: "cars" });
  expect(page().queryByRole("article", { name: "Close the thread" })).toBeNull();
  expect(page().queryByRole("button", { name: "Close the thread" })).toBeNull();
});

test("in a project that moves nothing the question says what taking means", async () => {
  await open([FIRST]);
  await press("Close the thread");
  const asked = within(page().getByRole("article", { name: "Close the thread" }));
  expect(
    asked.getByText(
      "The result is confirmed. This project moves nothing. The work stays on the branch of the thread.",
    ),
  ).toBeTruthy();

  cleanup();
  giveMoving({ remote: "https://git.example.org/one/parking.git" });
  await open([FIRST]);
  await press("Close the thread");
  expect(page().getByText(/start at its remote\. The project does not name what runs there/)).toBeTruthy();
});

/** What stands below a button of the question on closing. */
function hintOf(button: string): string | undefined {
  const id = page().getByRole("button", { name: button }).getAttribute("aria-describedby");
  return document.getElementById(id ?? "")?.textContent.trim();
}

const NO_COMMIT = { branch: null, commit: null };

test.each([
  [
    "work",
    {},
    "The work comes into the start of the project. New threads then start with it.",
    "The work stays on the branch of the thread. New threads do not start with it.",
  ],
  [
    "nothing",
    NO_COMMIT,
    "The result is confirmed. The thread changed nothing in the repository, so nothing is moved.",
    "The thread changed nothing in the repository.",
  ],
  [
    "a file of the project alone",
    { ...NO_COMMIT, files: [aFile("offer.docx")] },
    "The result is confirmed. The thread changed nothing in the repository, so nothing is moved.",
    "The thread changed nothing in the repository. The files that the thread saved stay in the project.",
  ],
  [
    "work of a run that did not finish",
    { state: "failed" as const },
    "The result is confirmed. No run that finished left work, so nothing is moved.",
    "The work stays on the branch of the thread. New threads do not start with it.",
  ],
])("the question on closing fits a thread that left %s", async (_, run, taken, given) => {
  giveMoving();
  await open([{ ...FIRST, ...run }]);
  await press("Close the thread");
  expect(hintOf("Take the result")).toBe(taken);
  expect(hintOf("Close without the result")).toBe(given);
});

test("while a run works the question says what the thread changed so far", async () => {
  giveMoving();
  await open([
    { ...FIRST, ...NO_COMMIT },
    aRunOf("cars", 2, { state: "running" }),
  ]);
  await press("Close the thread");
  expect(hintOf("Close without the result")).toBe(
    "The thread changed nothing in the repository so far. A run that works or waits still has its turn.",
  );
});

test("without a repository the question on closing speaks of none that changed", async () => {
  giveMoving({ repository: null });
  await open([{ ...FIRST, ...NO_COMMIT, files: [aFile("offer.docx")] }]);
  await press("Close the thread");
  expect(hintOf("Take the result")).toBe(
    "The result is confirmed. This project has no repository, so nothing is moved.",
  );
  expect(hintOf("Close without the result")).toBe(
    "The result is not confirmed. The files that the thread saved stay in the project.",
  );
});

test("the question says why the server refused to take a result", async () => {
  giveMoving();
  server.answers.set("/api/threads/cars/close", {
    status: 409,
    body: { detail: "A run of the thread works or waits." },
  });
  // A task was entered on another page, and this one does not know it yet.
  await open([FIRST]);
  await press("Close the thread");
  await press("Take the result");
  const asked = within(page().getByRole("article", { name: "Close the thread" }));
  expect(asked.getByRole("alert").textContent).toBe("A run of the thread works or waits.");
});

const FROM_IT = "/api/projects/parking/points?thread_id=cars&most=100";

/** Entries of the memory that came from the thread, so many of them in use. */
function giveEntries(inUse: number, changes: Partial<Point> = {}) {
  const page = aPointPage([aPoint(30, { level: "project", ...changes })]);
  page.by_state.in_use = inUse;
  server.gives.set(FROM_IT, page);
}

test("who closes without the result reads which entries of the memory stay in use", async () => {
  giveMoving();
  giveEntries(3);
  await open([FIRST]);
  await press("Close the thread");
  const giveUp = page().getByRole("button", { name: "Close without the result" });
  const hint = () =>
    document.getElementById(giveUp.getAttribute("aria-describedby") ?? "")?.textContent;
  expect(hint()).toMatch(
    /3 entries of the memory came from this thread\. They stay in use\. See them$/,
  );
  expect(page().getByRole("link", { name: "See them" }).getAttribute("href")).toBe(
    "#/projects/parking/memory/cars",
  );
  giveEntries(1);
  await tell({ what: "memory", project_id: "parking" });
  expect(hint()).toMatch(/ 1 entry of the memory came from this thread\. It stays in use\. See it$/);
  giveEntries(0);
  await tell({ what: "memory", project_id: "parking" });
  expect(hint()).not.toMatch(/memory/);
});

test("a thread that was closed without its result leads to its entries in use", async () => {
  giveMoving();
  giveEntries(2, { work_missing: "given_up" });
  const result = { state: "not_asked", taken: false, commit: null, start_branch: null } as const;
  await open([FIRST], { state: "closed", result });
  const said = () =>
    page().getByRole("region", { name: "Result of the thread" }).textContent;
  expect(said()).toMatch(/2 entries of the memory came from this thread\. They stay in use\./);
  expect(page().getByRole("link", { name: "See them" }).getAttribute("href")).toBe(
    "#/projects/parking/memory/cars",
  );
  // What was not brought in yet is not given up.
  giveEntries(2, { work_missing: "not_in" });
  await tell({ what: "memory", project_id: "parking" });
  expect(said()).not.toMatch(/memory/);
});

test("a result is taken when every run of the thread is at its end", async () => {
  giveMoving();
  const wait = aRunOf("cars", 2, { state: "waiting" });
  await open([FIRST, wait]);
  await press("Close the thread");
  const asked = within(page().getByRole("article", { name: "Close the thread" }));
  const take = asked.getByRole("button", { name: "Take the result" });
  expect(take).toHaveProperty("disabled", true);
  expect(asked.getByText(/taken when all are at their end/)).toBeTruthy();
  // The thread can be closed without its result.
  expect(asked.getByRole("button", { name: "Close without the result" })).toHaveProperty(
    "disabled",
    false,
  );
  expect(asked.getByText(/still has its turn\.$/)).toBeTruthy();

  give([FIRST, { ...wait, state: "stopped" }]);
  await tell({ what: "run", run_id: "cars-2", thread_id: "cars" });
  expect(take).toHaveProperty("disabled", false);
  expect(asked.getByText(/comes into the start of the project/)).toBeTruthy();
  expect(asked.queryByText(/still has its turn/)).toBeNull();
});

test("what waits in a line that is held does not come to its end by itself", async () => {
  giveMoving();
  const wait = aRunOf("cars", 2, { state: "waiting" });
  await open([{ ...FIRST, state: "failed" }, wait], {
    held_by: "cars-1",
    held_for: "failure",
  });
  await press("Close the thread");
  const asked = within(page().getByRole("article", { name: "Close the thread" }));
  expect(asked.getByRole("button", { name: "Take the result" })).toHaveProperty(
    "disabled",
    true,
  );
  expect(asked.getByText(/Let it go on or take the task out first\.$/)).toBeTruthy();
  expect(asked.getByText(/What waits begins when the line goes on\.$/)).toBeTruthy();
  expect(asked.queryByText(/still has its turn/)).toBeNull();
});

test("a closed thread says what became of its result", async () => {
  giveMoving();
  await open([FIRST], {
    state: "closed",
    result: {
      state: "brought_in",
      taken: true,
      commit: "0123456789abcdef",
      start_branch: "main",
    },
  });
  const head = within(page().getByRole("banner"));
  expect(head.getByText("closed")).toBeTruthy();
  expect(head.getByText("brought in")).toBeTruthy();
  const result = within(page().getByRole("region", { name: "Result of the thread" }));
  expect(result.getByText(/New threads start with it\.$/)).toBeTruthy();
  expect(result.getByText("main")).toBeTruthy();
  expect(result.queryByRole("button")).toBeNull();
});

/** The run in which an agent brings the result together with the start. */
const JOINING = aRunOf("cars", 2, {
  entered_by: "server",
  purpose: "joining",
  state: "finished",
  branch: "officina/second/agent",
  commit: "3333333cccc",
});

function theResult() {
  return within(page().getByRole("region", { name: "Result of the thread" }));
}

test("a closed thread leads to the agent that brings its result together", async () => {
  giveMoving();
  await open([FIRST, { ...JOINING, state: "running", branch: null, commit: null }], {
    state: "closed",
    result: { state: "joining", taken: true, commit: null, start_branch: "main" },
  });
  // A run works, so the head does not say that all is over.
  const head = within(page().getByRole("banner"));
  expect(head.getByText("running")).toBeTruthy();
  expect(head.getByText("being brought together")).toBeTruthy();
  const link = theResult().getByRole("link", { name: "run 2" });
  expect(link.getAttribute("href")).toBe("#/runs/cars-2");
  expect(link.parentElement?.textContent).toBe("The agent works in run 2 of this thread.");
  expect(theResult().queryByRole("button")).toBeNull();
  expect(
    page().getByText(
      "The thread is closed. It takes no more tasks. An agent still brings its result together with the start of the project. After that the thread can be opened again.",
    ),
  ).toBeTruthy();
  expect(page().queryByRole("button", { name: "Open it again" })).toBeNull();

  // A second agent reads what the first one did.
  server.gives.set("/api/threads/cars/runs", [
    FIRST,
    JOINING,
    aRunOf("cars", 3, { state: "running", entered_by: "server", purpose: "check" }),
  ]);
  await tell({ what: "run", run_id: "cars-3", thread_id: "cars" });
  expect(
    theResult().getByRole("link", { name: "run 3" }).parentElement?.textContent,
  ).toBe("A second agent checks the work in run 3 of this thread.");
});

test("what the server lets an agent make is not the work of the thread", async () => {
  giveMoving();
  await open([FIRST, JOINING], {
    state: "closed",
    result: { state: "joining", taken: true, commit: null, start_branch: "main" },
  });
  const work = within(page().getByRole("region", { name: "Work of the thread" }));
  expect(work.getByText("2222222")).toBeTruthy();
  expect(work.queryByText("3333333")).toBeNull();
  expect(work.getByText("officina/first/agent")).toBeTruthy();
});

test("a run that the server entered says what it is for and folds its task", async () => {
  giveMoving();
  const runs = [FIRST, { ...JOINING, task: "Bring both together.", answer: "Both are in." }];
  await open([
    ...runs,
    aRunOf("cars", 3, { entered_by: "server", purpose: "check" }),
    aRunOf("cars", 4, { entered_by: "coordinator" }),
  ]);
  const said = (place: number) =>
    page().getByRole("article", { name: `Run ${String(place)}` }).querySelector(".said");
  expect(said(1)?.querySelector("small")?.textContent).toMatch(/^Task 1, /);
  expect(said(2)?.querySelector("small")?.textContent).toMatch(/^Task 2 from the server, /);
  expect(said(3)?.querySelector("small")?.textContent).toMatch(/^Task 3 from the server, /);
  expect(said(4)?.querySelector("small")?.textContent).toMatch(/^Task 4 from the coordinator, /);
  expect(said(2)?.textContent).toContain("lets an agent bring the result of this thread");
  expect(said(3)?.textContent).toContain("lets a second agent check how both were brought");
  expect(said(4)?.textContent).toContain("task cars-4");
  const task = turn(2).getByText("Bring both together.");
  expect(task.closest("details")?.open).toBe(false);
  expect(turn(2).getByText("Both are in.")).toBeTruthy();
});

test("a result that stayed out says why, and the open thread asks again", async () => {
  giveMoving();
  await open([FIRST, JOINING], {
    result: {
      state: "beside",
      taken: true,
      commit: null,
      start_branch: "main",
      reason: "tests_failed",
      said: "The test of the prices failed.",
    },
  });
  const head = within(page().getByRole("banner"));
  expect(head.getByText("open again")).toBeTruthy();
  expect(head.getByText("not brought in")).toBeTruthy();
  expect(theResult().getByText(/After that a test failed\./)).toBeTruthy();
  // The words of the agent stand apart from those of the page, with the way to its run.
  const said = theResult().getByText("The test of the prices failed.");
  expect(said.className).toBe("quoted");
  const fold = said.closest("details");
  expect(fold?.querySelector("summary")?.textContent).toBe("What the agent said");
  expect(fold?.open).toBe(true);
  expect(theResult().getByRole("link", { name: "run 2" })).toBeTruthy();

  // The thread takes a task that removes the reason, or it is closed once more.
  expect(nextTask()).toBeTruthy();
  expect(theResult().getByText(/^The thread is open again\./)).toBeTruthy();
  await press("Ask again", theResult());
  expect(server.sent).toEqual([
    { method: "POST", path: "/api/threads/cars/bring-in", body: undefined },
  ]);
});

test("a long text of the agent is folded, and none is asked for when nothing was said", async () => {
  giveMoving();
  const beside = { state: "beside", taken: true, commit: null, start_branch: "main" } as const;
  await open([FIRST, JOINING], {
    result: { ...beside, reason: "refused", said: "It is wrong. ".repeat(40) },
  });
  const fold = theResult().getByText("What the agent said").closest("details");
  expect(fold?.open).toBe(false);

  cleanup();
  await open([FIRST], {
    state: "closed",
    result: { ...beside, reason: "no_agent", said: null },
  });
  expect(theResult().getByText(/This server has no agent that brings both together/)).toBeTruthy();
  expect(theResult().queryByText("What the agent said")).toBeNull();
});

test("after a folder in use or a failure a person asks again", async () => {
  giveMoving();
  await open([FIRST], {
    state: "closed",
    result: { state: "in_use", taken: true, commit: null, start_branch: "main" },
  });
  expect(theResult().getByText(/Someone works in the folder of the repository/)).toBeTruthy();
  await press("Ask again", theResult());
  expect(server.sent).toEqual([
    { method: "POST", path: "/api/threads/cars/bring-in", body: undefined },
  ]);
  give([FIRST], {
    state: "closed",
    result: { state: "failed", taken: true, commit: null, start_branch: null },
  });
  await tell({ what: "thread", thread_id: "cars" });
  expect(theResult().getByText("not brought in")).toBeTruthy();
  server.answers.set("/api/threads/cars/bring-in", {
    status: 409,
    body: { detail: "The project is archived." },
  });
  await press("Ask again", theResult());
  expect(theResult().getByRole("alert").textContent).toBe("The project is archived.");
});

test("a result that nobody took is taken later", async () => {
  giveMoving();
  await open([FIRST], {
    state: "closed",
    result: { state: "not_asked", taken: false, commit: null, start_branch: null },
  });
  expect(theResult().getByText("not taken")).toBeTruthy();
  await press("Take the result", theResult());
  expect(server.sent).toEqual([
    { method: "POST", path: "/api/threads/cars/bring-in", body: undefined },
  ]);

  // Where the project moves nothing, the server would refuse it.
  cleanup();
  giveMoving({ moves_start: false });
  await open([FIRST], {
    state: "closed",
    result: { state: "not_asked", taken: false, commit: null, start_branch: null },
  });
  expect(theResult().getByText("on its branch")).toBeTruthy();
  expect(theResult().queryByRole("button")).toBeNull();
});

test("a thread of before the results were kept says so and can be taken in", async () => {
  giveMoving();
  await open([FIRST], { state: "closed", result: null });
  expect(theResult().getByText("not known")).toBeTruthy();
  // Two words alone say too little at the head.
  expect(within(page().getByRole("banner")).queryByText("not known")).toBeNull();
  expect(theResult().getByRole("button", { name: "Take the result" })).toBeTruthy();
});

test("a closed thread without a word on its result says nothing about it", async () => {
  await open([FIRST], { state: "closed", result: null });
  expect(page().queryByRole("region", { name: "Result of the thread" })).toBeNull();
  expect(within(page().getByRole("banner")).getByText("closed")).toBeTruthy();

  // A server of an earlier version leaves the field out.
  cleanup();
  giveMoving();
  const older = aThread("cars", { state: "closed" });
  delete older.result;
  server.gives.set("/api/threads/cars", older);
  server.gives.set("/api/threads/cars/runs", [FIRST]);
  window.location.hash = "#/threads/cars";
  render(<App />);
  await join();
  expect(page().queryByRole("region", { name: "Result of the thread" })).toBeNull();
});

const KIM = { id: "u2", name: "Kim" };
/** What a person took after the first run, before somebody opened the thread again. */
const TAKEN = {
  state: "brought_in",
  taken: true,
  commit: "2222222bbbb",
  start_branch: "main",
  counts_to: 1,
} as const;
const SECOND = { ...FIRST, ...aRunOf("cars", 2), state: "finished" as const };

test("a thread that is open again says what was taken before", async () => {
  giveMoving();
  await open([FIRST, SECOND], { taken_before: { ...TAKEN, confirmed_by_user: KIM } });
  const head = within(page().getByRole("banner"));
  expect(head.getByText("taken up to run 1")).toBeTruthy();
  expect(theResult().getByText(/What comes after run 1 has to be taken anew\.$/)).toBeTruthy();
  const link = theResult().getByRole("link", { name: "run 1" });
  expect(link.getAttribute("href")).toBe("#/runs/cars-1");
  expect(link.parentElement?.textContent).toBe(
    "Kim took the result up to run 1. The start of the project holds that work.",
  );
  expect(theResult().queryByRole("button")).toBeNull();
  // The coordinator has no name there.
  give([FIRST, SECOND], { taken_before: TAKEN });
  await tell({ what: "thread", thread_id: "cars" });
  expect(theResult().getByText(/^The result up to/).textContent).toBe(
    "The result up to run 1 was taken before. The start of the project holds that work.",
  );
});

test("later work that nobody took is said beside what was taken", async () => {
  giveMoving();
  await open([FIRST, { ...SECOND, commit: "3333333cccc" }], {
    state: "closed",
    result: { state: "not_asked", taken: false, commit: null, start_branch: null },
    taken_before: TAKEN,
  });
  expect(theResult().getByText("not taken after run 1")).toBeTruthy();
  expect(theResult().getByText(/^The result up to/)).toBeTruthy();
  await press("Take the result", theResult());
  expect(server.sent.at(-1)?.path).toBe("/api/threads/cars/bring-in");
  // A run without work leaves nothing to take.
  cleanup();
  await open([FIRST, { ...SECOND, ...NO_COMMIT }], {
    state: "closed",
    result: { state: "not_asked", taken: false, commit: null, start_branch: null },
    taken_before: TAKEN,
  });
  expect(theResult().getByText("no work after run 1")).toBeTruthy();
  expect(theResult().queryByRole("button")).toBeNull();
});

const STAYS = " What was taken before stays taken.";

test.each([
  [
    "no run",
    null,
    "It was taken before, and no run came since. Nothing more follows.",
    `No run came after run 1.${STAYS}`,
  ],
  [
    "work",
    { commit: "3333333cccc" },
    "The work comes into the start of the project. New threads then start with it.",
    `What came after run 1 stays on the branch of the thread. New threads do not start with it.${STAYS}`,
  ],
  [
    "nothing but a file",
    { ...NO_COMMIT, files: [aFile("offer.docx")] },
    "The result is confirmed. After run 1 the thread changed nothing in the repository, so nothing is moved.",
    `After run 1 the thread changed nothing in the repository. The files that the thread saved stay in the project.${STAYS}`,
  ],
  [
    "work of a run that did not finish",
    { commit: "3333333cccc", state: "failed" as const },
    "The result is confirmed. After run 1 no run that finished left work, so nothing is moved.",
    `What came after run 1 stays on the branch of the thread. New threads do not start with it.${STAYS}`,
  ],
])("after %s the question on closing knows what was taken before", async (_, later, taken, given) => {
  giveMoving();
  const runs = later === null ? [FIRST] : [FIRST, { ...SECOND, ...later }];
  await open(runs, { taken_before: TAKEN });
  await press("Close the thread");
  expect(hintOf("Take the result")).toBe(taken);
  expect(hintOf("Close without the result")).toBe(given);
});

test("what was taken where nothing followed is brought in once the project does that", async () => {
  giveMoving();
  await open([FIRST], { taken_before: { ...TAKEN, state: "not_asked" } });
  await press("Close the thread");
  expect(hintOf("Take the result")).toBe(
    "The work comes into the start of the project. New threads then start with it.",
  );
  // Without a repository the answers are all that somebody took.
  cleanup();
  giveMoving({ repository: null });
  await open([FIRST, { ...SECOND, ...NO_COMMIT }], {
    taken_before: { ...TAKEN, state: "not_asked" },
  });
  await press("Close the thread");
  expect(hintOf("Close without the result")).toBe(
    `What came after run 1 is not confirmed.${STAYS}`,
  );
});

const AT_REMOTE = { remote: "https://git.example.org/one/parking.git" };

test.each([
  ["forgejo", "requested", "When the earlier request is still open, it shows this work then."],
  ["github", "pushed", "When a request for this branch is open there, it shows this work then."],
] as const)("further work goes to the request of before at %s", async (git_server, state, words) => {
  giveMoving({ ...AT_REMOTE, git_server });
  const made = { number: 7, address: "https://git.example.org/one/parking/pulls/7" };
  const before = { ...TAKEN, state, request_to_merge: state === "requested" ? made : null };
  await open([FIRST, { ...SECOND, commit: "3333333cccc" }], { taken_before: before });
  expect(theResult().queryAllByRole("link", { name: "Request to merge 7" })).toHaveLength(
    state === "requested" ? 1 : 0,
  );
  await press("Close the thread");
  expect(hintOf("Take the result")).toContain(words);
  // The same request with the result of now stands there once.
  give([FIRST, { ...SECOND, commit: "3333333cccc" }], {
    state: "closed",
    result: { ...before, counts_to: null },
    taken_before: before,
  });
  await tell({ what: "thread", thread_id: "cars" });
  expect(theResult().queryAllByRole("link", { name: "Request to merge 7" })).toHaveLength(
    state === "requested" ? 1 : 0,
  );
});

/** The run in which an agent takes the result to the Git server. */
const REQUESTING = aRunOf("cars", 2, {
  entered_by: "server",
  purpose: "request_to_merge",
  state: "finished",
});

test.each([
  ["forgejo", "The work is pushed to Forgejo with a request to merge."],
  [
    "github",
    "The branch of the thread is pushed to GitHub. A person makes the request to merge there.",
  ],
] as const)("the question on closing says what goes to %s", async (git_server, words) => {
  giveMoving({ ...AT_REMOTE, git_server });
  await open([FIRST]);
  await press("Close the thread");
  expect(hintOf("Take the result")).toBe(words);
});

function closedWith(result: Partial<NonNullable<Thread["result"]>>): Partial<Thread> {
  const { state = "not_asked" } = result;
  const taken = state !== "not_asked";
  return {
    state: "closed",
    result: { state, taken, commit: null, start_branch: null, ...result },
  };
}

test("a result becomes a request to merge, and the page leads to it", async () => {
  giveMoving({ ...AT_REMOTE, git_server: "forgejo" });
  await open([FIRST], closedWith({ state: "waiting" }));
  expect(theResult().getByText("being stored")).toBeTruthy();

  give([FIRST, { ...REQUESTING, state: "running" }], closedWith({ state: "requesting" }));
  await tell({ what: "run", run_id: "cars-2", thread_id: "cars" });
  await tell({ what: "thread", thread_id: "cars", project_id: "parking" });
  expect(theResult().getByRole("link", { name: "run 2" })).toBeTruthy();
  expect(page().getByText(/Its result is on its way to the Git server\. After that/)).toBeTruthy();

  const address = "https://git.example.org/one/parking/pulls/12";
  give(
    [FIRST, REQUESTING],
    closedWith({ state: "requested", request_to_merge: { number: 12, address } }),
  );
  await tell({ what: "thread", thread_id: "cars", project_id: "parking" });
  const link = theResult().getByRole("link", { name: "Request to merge 12" });
  expect(link.getAttribute("href")).toBe(address);
  expect(link.getAttribute("rel")).toContain("noopener");
  // Nobody looks what became of it.
  expect(theResult().queryByText(/open/)).toBeNull();
  expect(theResult().queryByRole("button")).toBeNull();
  expect(page().queryByText(/^Nothing is pushed/)).toBeNull();
});

test("an address of another kind is no link", async () => {
  giveMoving({ ...AT_REMOTE, git_server: "forgejo" });
  const made = { number: 12, address: "javascript:alert(1)" };
  await open([FIRST], closedWith({ state: "requested", request_to_merge: made }));
  expect(theResult().getByText("Request to merge 12")).toBeTruthy();
  expect(theResult().queryByRole("link", { name: "Request to merge 12" })).toBeNull();
});

test.each([
  ["no_agent", "no request", /This server has no agent for that\./],
  ["not_finished", "no request", /The agent that was to do it did not finish\./],
  ["no_request", "no request", /shows no request to merge for this result/],
  ["not_pushed", "no request", /does not hold this result/],
  ["target_refused", "no request", /The settings of the project can name another one/],
  ["remote_silent", "not known", /did not answer\. So nobody knows whether the result is there/],
] as const)("a result without a request says why: %s", async (reason, short, why) => {
  giveMoving({ ...AT_REMOTE, git_server: "gitea" });
  await open([FIRST, REQUESTING], closedWith({ state: "not_requested", taken: true, reason }));
  expect(theResult().getByText(short)).toBeTruthy();
  expect(theResult().getByText(why).textContent).not.toContain("brought both together");
  await press("Try again");
  expect(server.sent.at(-1)?.path).toBe("/api/threads/cars/bring-in");
});

test("at GitHub the page speaks of a push and of no request by the agent", async () => {
  giveMoving({ ...AT_REMOTE, git_server: "github" });
  await open([FIRST, { ...REQUESTING, state: "running" }], closedWith({ state: "requesting" }));
  expect(theResult().getByText(/on its way to the Git server\. The branch of the thread is pushed to GitHub\./)).toBeTruthy();
  cleanup();
  await open([FIRST, REQUESTING], closedWith({ state: "not_requested", reason: "not_pushed" }));
  expect(theResult().getByText("not pushed")).toBeTruthy();
  expect(theResult().queryByText("no request")).toBeNull();
});

test("a taken result that stays on its branch can still go to the Git server", async () => {
  giveMoving({ ...AT_REMOTE, git_server: "github" });
  await open([FIRST], closedWith({ taken: true }));
  expect(theResult().getByText(/goes to the Git server when a person asks for that/)).toBeTruthy();
  expect(theResult().getByRole("button", { name: "Take it to the Git server" })).toBeTruthy();
  cleanup();
  await open([FIRST], closedWith({}));
  // Nothing leaves the system that nobody took.
  expect(theResult().getByText(/^The thread was closed without taking its result/)).toBeTruthy();
  expect(theResult().queryByRole("button")).toBeNull();
});

test("a result that waited when the Git server was named goes there when a person asks", async () => {
  giveMoving({ ...AT_REMOTE, git_server: "forgejo" });
  await open(
    [FIRST],
    closedWith({ state: "not_requested", reason: "confirmed_before", taken: true }),
  );
  expect(theResult().getByText("on its branch")).toBeTruthy();
  expect(theResult().getByText(/so nothing was sent there/).textContent).not.toContain(
    "as it should",
  );
  await press("Take it to the Git server");
  expect(server.sent.at(-1)?.path).toBe("/api/threads/cars/bring-in");
});

test("a request that was there before is linked and not called one of this run", async () => {
  giveMoving({ ...AT_REMOTE, git_server: "gitea" });
  const address = "https://git.example.org/one/parking/pulls/7";
  await open(
    [FIRST, REQUESTING],
    closedWith({
      state: "not_requested",
      reason: "made_before",
      taken: true,
      request_to_merge: { number: 7, address },
    }),
  );
  expect(theResult().getByText("request there")).toBeTruthy();
  expect(theResult().getByText(/already, so no new one was made/)).toBeTruthy();
  expect(theResult().getByRole("link", { name: "Request to merge 7" })).toBeTruthy();
  expect(theResult().queryByRole("button")).toBeNull();
});
