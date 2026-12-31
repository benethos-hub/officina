import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { App } from "../App";
import type { Agent, FileOfText } from "../api/types";
import {
  FakeServer,
  aProject,
  aQuestion,
  aRun,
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
  server.gives.set("/api/projects/parking", aProject("parking"));
  server.answers.set("/api/files/fees.csv", { status: 201, body: { id: "f1" } });
  URL.createObjectURL = () => "blob:picture";
  URL.revokeObjectURL = vi.fn();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

async function open(address: string) {
  window.location.hash = address;
  render(<App />);
  await join();
}

function page() {
  return within(screen.getByRole("main"));
}

const FEES = new File(["a;b"], "fees.csv", { type: "text/csv" });

async function pick(...files: File[]) {
  fireEvent.change(page().getByLabelText("Files to add"), { target: { files } });
  await settle();
}

async function write(field: string, text: string, button: string) {
  fireEvent.change(page().getByRole("textbox", { name: field }), { target: { value: text } });
  fireEvent.click(page().getByRole("button", { name: button }));
  await settle();
}

function giveThread() {
  server.gives.set("/api/threads/cars", aThread("cars"));
  server.gives.set("/api/threads/cars/runs", [aRunOf("cars", 1, { state: "finished" })]);
}

function giveConsole(files: FileOfText[] = []) {
  const talk = aThread("talk", { kind: "console", title: "Console" });
  server.gives.set("/api/runs?project=parking", []);
  server.gives.set("/api/waiting?project=parking", []);
  server.gives.set("/api/waiting/lines?project=parking", []);
  server.gives.set("/api/projects/parking/notes", []);
  server.gives.set("/api/projects/parking/threads", [talk]);
  server.gives.set("/api/threads/talk", talk);
  server.gives.set("/api/threads/talk/runs", [
    aRunOf("talk", 1, { state: "finished", answer: "Done.", attachments: files }),
  ]);
}

test("the next task of a thread names the files that go with it", async () => {
  giveThread();
  await open("#/threads/cars");
  await pick(FEES);
  expect(server.sent).toEqual([{ method: "POST", path: "/api/files/fees.csv", body: FEES }]);
  expect(page().getByText(/The files become attachments of the project\./)).toBeTruthy();
  await write("The next task", "Add up the fees.", "Add the task");
  expect(server.sent[1]).toEqual({
    method: "POST",
    path: "/api/threads/cars/runs",
    body: { task: "Add up the fees.", let_line_go_on: false, attachments: ["f1"] },
  });
  expect(page().queryByRole("list", { name: "Files that go with the text" })).toBeNull();
  expect(page().queryByText(/The files become attachments/)).toBeNull();
});

test("a thread of a project with its files on a disk takes no file with a task", async () => {
  server.gives.set("/api/projects/parking", aProject("parking", { files_at: "disk" }));
  giveThread();
  await open("#/threads/cars");
  const plus = page().getByRole<HTMLButtonElement>("button", { name: /lie on a disk/ });
  expect(plus.disabled).toBe(true);
  expect(page().queryByRole("button", { name: "Add files" })).toBeNull();
});

test("a text to the coordinator names the files that go with it", async () => {
  giveConsole();
  await open("#/consoles/parking");
  await pick(FEES);
  expect(page().getByText(/The files become attachments of the project\./)).toBeTruthy();
  await write("To the coordinator", "Have the fees added up.", "Send");
  expect(server.sent[1]).toEqual({
    method: "POST",
    path: "/api/threads/talk/runs",
    body: { task: "Have the fees added up.", let_line_go_on: true, attachments: ["f1"] },
  });
  expect(page().queryByRole("list", { name: "Files that go with the text" })).toBeNull();
});

test("the console shows the files that went with a text as cards", async () => {
  const sent = { id: "f1", name: "fees.csv", version: 1, kind: "text/csv", size: 3 };
  giveConsole([{ ...sent, named_before: null }]);
  await open("#/consoles/parking");
  const cards = within(page().getByRole("group", { name: "Files that went with the text" }));
  expect(cards.getByText("fees.csv")).toBeTruthy();
});

test("the console of a project with its files on a disk takes no file", async () => {
  server.gives.set("/api/projects/parking", aProject("parking", { files_at: "disk" }));
  giveConsole();
  await open("#/consoles/parking");
  expect(
    page().getByRole<HTMLButtonElement>("button", { name: /lie on a disk/ }).disabled,
  ).toBe(true);
});

/** A run of the project parking at work, as its page follows it. */
async function openRun(...agents: Agent[]) {
  server.gives.set("/api/runs/one", aRun("one", { state: "running", project_id: "parking" }));
  await open("#/runs/one");
  act(() => FakeSocket.to("/api/live/runs/one?after=0").onopen?.());
  change(...agents);
  await settle();
}

function change(...agents: Agent[]) {
  const socket = FakeSocket.to("/api/live/runs/one?after=0");
  act(() => {
    for (const agent of agents) socket.send({ kind: "agent_changed", agent });
  });
}

test("a message to an agent names the files that go with it", async () => {
  await openRun(anAgent("a", null));
  await pick(FEES);
  expect(page().getByText(/The files become attachments of the project\./)).toBeTruthy();
  await write("Message to 1 reader", "Use this table.", "Send");
  expect(server.sent[1]).toEqual({
    method: "POST",
    path: "/api/agents/a/messages",
    body: { text: "Use this table.", attachments: ["f1"] },
  });
  expect(page().queryByRole("list", { name: "Files that go with the text" })).toBeNull();
});

test("a file at the field waits when its agent ends, and goes to no other one", async () => {
  const waits = anAgent("a", null, { state: "waiting" });
  await openRun(waits, anAgent("b", "a"));
  await pick(FEES);
  change(anAgent("b", "a", { state: "finished" }), anAgent("a", null));
  expect(page().getByRole("textbox", { name: "Message to 2 reader" })).toBeTruthy();
  expect(page().getByRole("list", { name: "Files that go with the text" })).toBeTruthy();
  // Without the file the field is empty, and there is nothing left to send.
  fireEvent.click(page().getByRole("button", { name: "Take fees.csv away" }));
  await settle();
  expect(page().queryByRole("textbox", { name: /Message to/ })).toBeNull();
});

test("a file stays at the run when its text becomes the next task", async () => {
  giveThread();
  server.gives.set("/api/threads/cars/runs", [aRunOf("cars", 1, { state: "running" })]);
  await open("#/threads/cars");
  const socket = FakeSocket.to("/api/live/runs/cars-1?after=0");
  act(() => {
    socket.send({ kind: "agent_changed", agent: anAgent("a", null) });
  });
  const run = within(page().getByRole("article", { name: "Run 1" }));
  fireEvent.change(run.getByLabelText("Files to add"), { target: { files: [FEES] } });
  await settle();
  fireEvent.change(run.getByRole("textbox"), { target: { value: "Use this table." } });
  giveThread();
  await tell({ what: "run", run_id: "cars-1", thread_id: "cars" });
  expect(run.getByText("Its files stay here.")).toBeTruthy();
  fireEvent.click(run.getByRole("button", { name: "Use it as the next task" }));
  const next = page().getByRole<HTMLTextAreaElement>("textbox", { name: "The next task" });
  expect(next.value).toBe("Use this table.");
  expect(run.getByText("fees.csv")).toBeTruthy();
  // No text is left that could become a task.
  expect(run.queryByRole("button", { name: "Use it as the next task" })).toBeNull();
});

test("an agent of a project with its files on a disk takes no file with a message", async () => {
  server.gives.set("/api/projects/parking", aProject("parking", { files_at: "disk" }));
  await openRun(anAgent("a", null));
  expect(
    page().getByRole<HTMLButtonElement>("button", { name: /lie on a disk/ }).disabled,
  ).toBe(true);
});

test("an answer to a question names the files that go with it", async () => {
  await openRun(anAgent("a", null, { state: "waiting", question: "Which table?" }));
  const asks = within(page().getByRole("region", { name: "Waiting for you" }));
  fireEvent.change(asks.getByLabelText("Files to add"), { target: { files: [FEES] } });
  await settle();
  expect(asks.getByText("The files become attachments of the project.")).toBeTruthy();
  fireEvent.change(asks.getByRole("textbox", { name: "Answer" }), {
    target: { value: "This one." },
  });
  fireEvent.click(asks.getByRole("button", { name: "Send the answer" }));
  await settle();
  expect(server.sent[1]).toEqual({
    method: "POST",
    path: "/api/agents/a/answer",
    body: { answer: "This one.", attachments: ["f1"] },
  });
});

test("the questions that wait for one project ask once where its files lie", async () => {
  const inParking = { project_id: "parking", project: "parking" };
  server.gives.set("/api/projects/parking", aProject("parking", { files_at: "disk" }));
  server.gives.set("/api/waiting", [aQuestion("a", inParking), aQuestion("b", inParking)]);
  await open("#/waiting");
  const off = page().getAllByRole<HTMLButtonElement>("button", { name: /lie on a disk/ });
  expect(off.map((plus) => plus.disabled)).toEqual([true, true]);
  expect(server.asked.filter((path) => path === "/api/projects/parking")).toHaveLength(1);
});

test("a field follows a project whose files move to a disk", async () => {
  giveThread();
  await open("#/threads/cars");
  expect(page().getByRole("button", { name: "Add files" })).toBeTruthy();
  server.gives.set("/api/projects/parking", aProject("parking", { files_at: "disk" }));
  await tell({ what: "project", project_id: "parking" });
  expect(page().queryByRole("button", { name: "Add files" })).toBeNull();
  expect(page().getByRole("button", { name: /lie on a disk/ })).toBeTruthy();
});
