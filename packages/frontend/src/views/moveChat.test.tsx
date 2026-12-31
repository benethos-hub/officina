import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Chat, FileOfText, RunOfThread, Thread } from "../api/types";
import { App } from "../App";
import {
  FakeServer,
  aChatPage,
  aProject,
  aRunOf,
  aThread,
  join,
  settle,
} from "../live/fakeServer";
import { ALL_SETTINGS, chatAddress, threadAddress } from "./address";

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
  server.gives.set("/api/chats", aChatPage([]));
  server.gives.set("/api/projects", [
    aProject("invoice-export", { files_at: "disk" }),
    aProject("old", { archived_at: "2026-01-02T03:04:05Z" }),
    aProject("parking"),
  ]);
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

const PATH = "/api/chats/c1";
const CHART: FileOfText = {
  id: "f1",
  name: "chart.png",
  version: 1,
  kind: "image/png",
  size: 2_000,
  named_before: null,
};

function aText(place: number, changes: Partial<RunOfThread> = {}): RunOfThread {
  return aRunOf("c1", place, {
    project_id: null,
    project: null,
    state: "finished",
    answer: "Yes.",
    ...changes,
  });
}

function give(runs: RunOfThread[]) {
  const chat: Chat = {
    id: "c1",
    title: "Tables",
    opened_at: "2026-01-02T03:04:05Z",
    opened_by_user: null,
    runs,
  };
  server.gives.set(PATH, chat);
}

/** Open the chat and the form that takes it into a project. */
async function open() {
  window.location.hash = chatAddress("c1");
  render(<App />);
  await join();
  fireEvent.click(screen.getByRole("button", { name: "Continue in a project" }));
  await settle();
  return within(screen.getByRole("form", { name: "Continue in a project" }));
}

function follows() {
  return within(screen.getByRole("list", { name: "What follows" }))
    .getAllByRole("listitem")
    .map((item) => item.textContent);
}

test("the form offers the projects that take a chat and says what follows", async () => {
  give([aText(1)]);
  const form = await open();
  const project = form.getByRole<HTMLSelectElement>("combobox", { name: "Project" });
  expect([...project.options].map((option) => option.textContent)).toEqual([
    "invoice-export",
    "parking",
  ]);
  expect(follows()).toEqual([
    "The chat becomes a thread of invoice-export and leaves the list of the chats.",
    "The next task goes to the agents of the project. They get its instructions, and its repository when it has one.",
    "From then on every user of this server sees the whole chat and its files, and there is no way back.",
  ]);
  expect(form.getByRole("button", { name: "Continue in invoice-export" })).toBeTruthy();
});

test("the chat goes into the picked project and the page shows its thread", async () => {
  give([aText(1, { attachments: [CHART] })]);
  const form = await open();
  fireEvent.change(form.getByRole("combobox", { name: "Project" }), {
    target: { value: "parking" },
  });
  expect(follows()[2]).toBe(
    "Its file becomes a file of the project. A file whose name is taken there gets a number behind its name.",
  );
  server.gives.delete(PATH);
  server.gives.set("/api/threads/c1", aThread("c1"));
  fireEvent.click(form.getByRole("button", { name: "Continue in parking" }));
  await settle();
  expect(server.sent).toEqual([
    { method: "POST", path: `${PATH}/move`, body: { project_id: "parking" } },
  ]);
  expect(window.location.hash).toBe(threadAddress("c1"));
});

test("a new project gets a name and the choice of a repository", async () => {
  give([aText(1)]);
  const form = await open();
  fireEvent.click(form.getByRole("button", { name: "A new project" }));
  const go = form.getByRole<HTMLButtonElement>("button", {
    name: "Enter the project and continue there",
  });
  expect(go.disabled).toBe(true);
  expect(follows()[0]).toBe(
    "The chat becomes a thread of the new project and leaves the list of the chats.",
  );
  expect(
    form.getByRole("link", { name: "settings for all projects" }).getAttribute("href"),
  ).toBe(ALL_SETTINGS);
  fireEvent.change(form.getByRole("textbox", { name: "Name" }), {
    target: { value: "table-files" },
  });
  fireEvent.click(form.getByRole("checkbox", { name: "The system makes a repository for it" }));
  expect(follows()[0]).toMatch(/a thread of table-files/);
  fireEvent.click(go);
  await settle();
  expect(server.sent[0]?.body).toEqual({
    new_project: { name: "table-files", makes_repository: true },
  });
});

test("without a project the form asks for a new one alone", async () => {
  server.gives.set("/api/projects", []);
  give([aText(1)]);
  const form = await open();
  expect(form.queryByRole("button", { name: "A project that is there" })).toBeNull();
  expect(form.getByRole("textbox", { name: "Name" })).toBeTruthy();
});

test("a chat whose agent still answers stays where it is", async () => {
  give([aText(1), aText(2, { state: "waiting", answer: null })]);
  const form = await open();
  expect(form.getByRole("alert").textContent).toBe(
    "The agent still answers. The chat can go on in a project once it is done.",
  );
  expect(form.queryByRole("list", { name: "What follows" })).toBeNull();
  const go = form.getByRole<HTMLButtonElement>("button", { name: /^Continue in/ });
  expect(go.disabled).toBe(true);
});

test("a chat with files does not go into a project whose files lie on a disk", async () => {
  give([aText(1, { attachments: [CHART] })]);
  const form = await open();
  expect(form.getByRole("alert").textContent).toMatch(
    /^The files of invoice-export lie on a disk, and the server cannot write there\./,
  );
  fireEvent.change(form.getByRole("combobox", { name: "Project" }), {
    target: { value: "parking" },
  });
  expect(form.queryByRole("alert")).toBeNull();
});

test("the form says why the server did not take the chat there", async () => {
  give([aText(1)]);
  server.answers.set(`${PATH}/move`, {
    status: 409,
    body: { detail: "The project is in the archive." },
  });
  const form = await open();
  fireEvent.click(form.getByRole("button", { name: /^Continue in/ }));
  await settle();
  expect(form.getByRole("alert").textContent).toBe("The project is in the archive.");
  expect(window.location.hash).toBe(chatAddress("c1"));
  fireEvent.click(form.getByRole("button", { name: "Stay in the chat" }));
  expect(screen.queryByRole("form", { name: "Continue in a project" })).toBeNull();
});

test("a thread that began as a chat shows where the chat ended", async () => {
  const moved: Thread = {
    ...aThread("c1", { title: "Tables" }),
    from_chat: { after_run: 2, moved_at: "2026-01-05T08:00:00Z" },
  };
  server.gives.set("/api/projects/parking", aProject("parking"));
  server.gives.set("/api/threads/c1", moved);
  server.gives.set("/api/threads/c1/runs", [
    aRunOf("c1", 1, { state: "finished" }),
    aRunOf("c1", 2, {
      state: "finished",
      attachments: [{ ...CHART, name: "chart-2.png", named_before: "chart.png" }],
    }),
    aRunOf("c1", 3, { state: "finished" }),
  ]);
  window.location.hash = threadAddress("c1");
  render(<App />);
  await join();
  const runs = screen.getByRole("log", { name: "The runs of the thread" });
  const entries = [...(runs.querySelector(".entries")?.children ?? [])];
  expect(
    entries.map((entry) => entry.getAttribute("aria-label") ?? entry.querySelector("b")?.textContent),
  ).toEqual(["Run 1", "Run 2", "Here a chat became a thread of parking", "Run 3"]);
  expect(runs.querySelector(".historymark time")?.getAttribute("datetime")).toBe(
    "2026-01-05T08:00:00Z",
  );
  const files = within(within(runs).getByRole("group", { name: "Files that went with the text" }));
  expect(files.getByText("chart-2.png")).toBeTruthy();
  expect(files.getByText("Sent as chart.png")).toBeTruthy();
});
