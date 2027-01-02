import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Chat, RunOfThread } from "../api/types";
import { App } from "../App";
import {
  FakeServer,
  aChatPage,
  aRun,
  aRunOf,
  aThread,
  anAgent,
  join,
  settle,
  tell,
} from "../live/fakeServer";
import { FakeSocket } from "../live/fakeSocket";
import { CHATS, NEW_CHAT, chatAddress, threadAddress } from "./address";

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
  server.gives.set("/api/chats", aChatPage([]));
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

const PATH = "/api/chats/c1";
const TITLE = "Which libraries write a table file?";

/** A text of the chat c1 with its answer. A chat has no project. */
function aText(place: number, changes: Partial<RunOfThread> = {}): RunOfThread {
  return aRunOf("c1", place, {
    project_id: null,
    project: null,
    task: `text ${String(place)}`,
    state: "finished",
    answer: `answer ${String(place)}`,
    ...changes,
  });
}

function give(runs: RunOfThread[], changes: Partial<Chat> = {}) {
  const chat: Chat = {
    id: "c1",
    title: TITLE,
    opened_at: "2026-01-02T03:04:05Z",
    opened_by_user: null,
    access: "owner",
    runs,
    ...changes,
  };
  server.gives.set(PATH, chat);
}

async function open(address = chatAddress("c1")) {
  window.location.hash = address;
  render(<App />);
  await join();
}

function page() {
  return within(screen.getByRole("main"));
}

function talk() {
  return within(page().getByRole("log", { name: "The talk" }));
}

/** Go to another page, as by a link of the bar. */
function leave() {
  window.location.hash = CHATS;
}

async function write(text: string) {
  fireEvent.change(page().getByRole("textbox", { name: "Your message" }), {
    target: { value: text },
  });
  fireEvent.click(page().getByRole("button", { name: "Send" }));
  await settle();
}

test("a chat shows each text with its answer, the newest at the end", async () => {
  give([aText(1), aText(2, { answer: "Two are **common**." })]);
  await open();
  expect(document.title).toBe(`${TITLE} - Officina`);
  expect(page().getByRole("heading", { level: 1, name: TITLE })).toBeTruthy();
  expect(page().getByRole("link", { name: "Chats" }).getAttribute("href")).toBe(CHATS);
  const turns = talk().getAllByRole("article");
  expect(turns.map((turn) => turn.getAttribute("aria-label"))).toEqual(["Run 1", "Run 2"]);
  const second = within(turns[1] as HTMLElement);
  expect(second.getByText("text 2").closest(".said")?.className).toBe("said mine");
  expect(second.getByText(/^You,/)).toBeTruthy();
  expect(second.getByText("common").tagName).toBe("STRONG");
  expect(second.getByRole("link", { name: "Run 2" }).getAttribute("href")).toBe("#/runs/c1-2");
});

// Both texts are long enough to be formatted beside the page. The stand-in for its worker
// does that on the thread of the test, and a deep text takes long. So each one is only as
// deep as it has to be. At 3,000 signs of quotation the library for Markdown fails. At 101
// lists it gives a tree that is one level deeper than the page takes.
test.each([
  ["quotations", ">".repeat(3000) + " x"],
  ["lists", "- ".repeat(101) + "word ".repeat(400) + "end"],
])("an answer with too many %s in one another leaves the page", async (_, answer) => {
  const said = vi.spyOn(console, "error").mockImplementation(() => undefined);
  give([aText(1, { answer })]);
  await open();
  expect(screen.getByRole("navigation", { name: "Pages" })).toBeTruthy();
  expect(talk().getByText("text 1")).toBeTruthy();
  await waitFor(() => {
    expect(talk().getByText(answer).className).toBe("");
  });
  expect(talk().getByText(answer).tagName).toBe("PRE");
  said.mockRestore();
});

test("the next text goes to the chat and the field is empty again", async () => {
  give([aText(1)]);
  await open();
  await write("And for a chart?");
  expect(server.sent).toEqual([
    { method: "POST", path: `${PATH}/runs`, body: { text: "And for a chart?" } },
  ]);
  const field = page().getByRole<HTMLTextAreaElement>("textbox", { name: "Your message" });
  expect(field.value).toBe("");
});

test("a text that the server refuses stays in the field", async () => {
  give([aText(1)]);
  server.answers.set(`${PATH}/runs`, { status: 409, body: { detail: "The chat was moved." } });
  await open();
  await write("And for a chart?");
  expect(page().getByRole("alert").textContent).toBe("The chat was moved.");
  const field = page().getByRole<HTMLTextAreaElement>("textbox", { name: "Your message" });
  expect(field.value).toBe("And for a chart?");
});

test("a message that came too late goes below what stands in the field", async () => {
  give([aText(1, { messages_not_taken: ["Free ones alone."] })]);
  await open();
  const field = page().getByRole<HTMLTextAreaElement>("textbox", { name: "Your message" });
  fireEvent.change(field, { target: { value: "And for a chart?" } });
  fireEvent.click(talk().getByRole("button", { name: "Use it as the next task" }));
  expect(field.value).toBe("And for a chart?\n\nFree ones alone.");
});

test("the page says that the next text waits while the agent answers", async () => {
  give([aText(1), aText(2, { state: "running", answer: null })]);
  server.gives.set("/api/runs/c1-2/agents", []);
  server.gives.set("/api/runs/c1-2/events", []);
  await open();
  expect(page().getByText(/The agent still answers. A text that you send now is next./)).toBeTruthy();
  // No text goes to the agent in the middle of its run.
  expect(page().getAllByRole("textbox")).toHaveLength(1);
  give([aText(1), aText(2)]);
  await tell({ what: "run", run_id: "c1-2", thread_id: "c1" });
  expect(page().queryByText(/The agent still answers/)).toBeNull();
  expect(talk().getByText("answer 2")).toBeTruthy();
});

test("a person stops the run that answers", async () => {
  give([aText(1), aText(2, { state: "running", answer: null })]);
  server.gives.set("/api/runs/c1-2/agents", []);
  server.gives.set("/api/runs/c1-2/events", []);
  await open();
  const turns = talk().getAllByRole("article");
  expect(within(turns[0] as HTMLElement).queryByRole("button", { name: "Stop the run" })).toBeNull();
  fireEvent.click(within(turns[1] as HTMLElement).getByRole("button", { name: "Stop the run" }));
  await settle();
  expect(server.sent).toEqual([
    { method: "POST", path: "/api/runs/c1-2/stop", body: undefined },
  ]);
});

test("a stop that the server refuses says why", async () => {
  give([aText(1, { state: "running", answer: null })]);
  server.answers.set("/api/runs/c1-1/stop", { status: 409, body: { detail: "It has ended." } });
  await open();
  fireEvent.click(talk().getByRole("button", { name: "Stop the run" }));
  await settle();
  expect(talk().getByRole("alert").textContent).toBe(
    "The run could not be stopped. It has ended.",
  );
});

test("a run that failed says why, and a text in line can be taken out", async () => {
  give([
    aText(1, {
      state: "failed",
      answer: null,
      failure: { error: "ModelError", message: "The model gave no answer." },
    }),
    aText(2, { state: "waiting", answer: null }),
  ]);
  await open();
  expect(talk().getByText("The agent failed with ModelError")).toBeTruthy();
  fireEvent.click(talk().getByRole("button", { name: "Take out run 2" }));
  await settle();
  expect(server.sent[0]?.path).toBe("/api/runs/c1-2/take-out");
});

test("a mark stands where the older part of the talk was summed up", async () => {
  const fold = aText(4, {
    task: "Sum it up.",
    answer: null,
    folds_to: 2,
    conversation: "The person asked about libraries for tables.",
  });
  give([aText(1), aText(2), aText(3), fold, aText(5)]);
  await open();
  const entries = [...(talk().getByText("text 1").closest(".entries")?.children ?? [])];
  const names = entries.map(
    (entry) => entry.getAttribute("aria-label") ?? entry.querySelector("b")?.textContent,
  );
  expect(names).toEqual([
    "Run 1",
    "Run 2",
    "The agent knows what stands above from a summary",
    "Run 3",
    "Run 5",
  ]);
  expect(talk().getByText("The person asked about libraries for tables.")).toBeTruthy();
  expect(talk().queryByText("Sum it up.")).toBeNull();
  expect(talk().getByRole("link", { name: "The run that wrote it" }).getAttribute("href")).toBe(
    "#/runs/c1-4",
  );
});

test("the page says so while the older part is summed up", async () => {
  give([aText(1), aText(2, { state: "running", answer: null, folds_to: 1 })]);
  await open();
  expect(talk().getAllByRole("article")).toHaveLength(1);
  expect(page().getByText(/The older part of the talk is summed up for the agent/)).toBeTruthy();
});

test("a long talk comes in parts, the older ones above", async () => {
  give(Array.from({ length: 25 }, (_, index) => aText(index + 1)));
  await open();
  expect(talk().getAllByRole("article")).toHaveLength(20);
  expect(talk().getAllByRole("article")[0]?.getAttribute("aria-label")).toBe("Run 6");
  fireEvent.click(talk().getByRole("button", { name: "Show more" }));
  await settle();
  expect(talk().getAllByRole("article")).toHaveLength(25);
});

test("a new chat begins with its first text and opens under its id", async () => {
  server.answers.set("/api/chats", { status: 201, body: { id: "c1" } });
  give([aText(1, { task: "Which libraries?", state: "opened", answer: null })]);
  await open(NEW_CHAT);
  expect(page().getByRole("heading", { level: 1, name: "New chat" })).toBeTruthy();
  expect(page().queryByRole("button", { name: "Rename" })).toBeNull();
  expect(talk().getByText(/Nothing was said yet/)).toBeTruthy();
  await write("Which libraries?");
  expect(server.sent).toEqual([
    { method: "POST", path: "/api/chats", body: { text: "Which libraries?" } },
  ]);
  expect(window.location.hash).toBe(chatAddress("c1"));
  await settle();
  expect(page().getByRole("heading", { level: 1, name: TITLE })).toBeTruthy();
  const field = page().getByRole<HTMLTextAreaElement>("textbox", { name: "Your message" });
  expect(field.value).toBe("");
});

test("a person who leaves before the new chat is there stays where they went", async () => {
  server.answers.set("/api/chats", { status: 201, body: { id: "c1" }, during: leave });
  give([aText(1)]);
  await open(NEW_CHAT);
  await write("Which libraries?");
  expect(server.sent).toHaveLength(1);
  expect(window.location.hash).toBe(CHATS);
});

test("a person gives a chat another title", async () => {
  give([aText(1)]);
  await open();
  fireEvent.click(page().getByRole("button", { name: "Rename" }));
  const form = within(page().getByRole("form", { name: "Rename the chat" }));
  const field = form.getByRole<HTMLInputElement>("textbox", { name: "Title of the chat" });
  expect(field.value).toBe(TITLE);
  expect(field.maxLength).toBe(80);
  expect(form.getByRole<HTMLButtonElement>("button", { name: "Keep" }).disabled).toBe(true);
  fireEvent.change(field, { target: { value: " Libraries for tables " } });
  give([aText(1)], { title: "Libraries for tables" });
  fireEvent.click(form.getByRole("button", { name: "Keep" }));
  await settle();
  expect(server.sent).toEqual([
    { method: "PATCH", path: PATH, body: { title: "Libraries for tables" } },
  ]);
  expect(page().getByRole("heading", { level: 1, name: "Libraries for tables" })).toBeTruthy();
  expect(page().queryByRole("form", { name: "Rename the chat" })).toBeNull();
});

test("a title that the server refuses stays in its form", async () => {
  give([aText(1)]);
  server.answers.set(PATH, { status: 422, body: { detail: "The title is too long." } });
  await open();
  fireEvent.click(page().getByRole("button", { name: "Rename" }));
  const form = within(page().getByRole("form", { name: "Rename the chat" }));
  fireEvent.change(form.getByRole("textbox"), { target: { value: "Another" } });
  fireEvent.click(form.getByRole("button", { name: "Keep" }));
  await settle();
  expect(form.getByRole("alert").textContent).toBe("The title is too long.");
  fireEvent.click(form.getByRole("button", { name: "Cancel" }));
  expect(page().queryByRole("form", { name: "Rename the chat" })).toBeNull();
});

test("the address of a chat that went into a project leads to its thread", async () => {
  server.gives.set("/api/threads/c1", aThread("c1"));
  await open();
  expect(window.location.hash).toBe(threadAddress("c1"));
});

const KIM = { id: "u2", name: "Kim" };

test("the owner shares the chat with a user, for reading or for writing", async () => {
  give([aText(1)]);
  server.gives.set(`${PATH}/members`, { members: [] });
  server.gives.set("/api/users/active", { users: [KIM] });
  await open();
  expect(page().queryByText(/^A chat of/)).toBeNull();
  fireEvent.click(page().getByRole("button", { name: "Share" }));
  await settle();
  const form = within(page().getByRole("form", { name: "Share the chat" }));
  const level = form.getByRole<HTMLSelectElement>("combobox", { name: "Access" });
  expect([...level.options].map((option) => option.textContent)).toEqual([
    "Reading",
    "Writing",
  ]);
  expect(level.value).toBe("read");
  fireEvent.change(form.getByRole("combobox", { name: "User" }), {
    target: { value: KIM.id },
  });
  fireEvent.change(level, { target: { value: "write" } });
  fireEvent.click(form.getByRole("button", { name: "Share" }));
  await settle();
  expect(server.sent).toEqual([
    { method: "PUT", path: `${PATH}/members/u2`, body: { access: "write" } },
  ]);
  fireEvent.click(page().getByRole("button", { name: "Close" }));
  expect(page().queryByRole("form", { name: "Share the chat" })).toBeNull();
});

test("a reader sees whose chat it is and why there is no field", async () => {
  give([aText(1, { entered_by_user: KIM })], { opened_by_user: KIM, access: "read" });
  await open();
  expect(page().getByText("A chat of Kim.")).toBeTruthy();
  expect(page().getByText("You can read this chat. Kim owns it.")).toBeTruthy();
  expect(page().queryByRole("textbox")).toBeNull();
  expect(page().queryByRole("button", { name: "Share" })).toBeNull();
});

test("a writer writes in the chat of another user and stops its run", async () => {
  const runs = [
    aText(1, { entered_by_user: KIM }),
    aText(2, { state: "running", answer: null }),
  ];
  give(runs, { opened_by_user: KIM, access: "write" });
  await open();
  expect(page().getByText("A chat of Kim.")).toBeTruthy();
  expect(page().getByRole("textbox", { name: "Your message" })).toBeTruthy();
  expect(page().getByRole("button", { name: "Stop the run" })).toBeTruthy();
  for (const name of ["Rename", "Share", "Continue in a project"]) {
    expect(page().queryByRole("button", { name })).toBeNull();
  }
  const [first] = talk().getAllByRole("article");
  expect(first?.querySelector(".said.theirs")?.textContent).toContain("Kim, ");
});

test("the page of a run of a chat says whose chat it is", async () => {
  give([aText(1)], { opened_by_user: KIM, access: "read" });
  server.gives.set("/api/runs/c1-1", aRun("c1-1", { thread_id: "c1", project_id: null }));
  server.gives.set("/api/runs/c1-1/points", []);
  await open("#/runs/c1-1");
  expect(page().getByText(/^A chat of Kim\. Entered by/)).toBeTruthy();
});

test("the page says so when the server knows no such chat", async () => {
  await open();
  expect(page().getByRole("alert").textContent).toBe("The server knows no chat with this id.");
});

test("the progress of a chat asks for the agents of its run alone", async () => {
  give([aText(1, { state: "running", answer: null })]);
  await open();
  const socket = FakeSocket.ofRun("c1-1");
  expect(socket.url).toMatch(/\/api\/live\/runs\/c1-1\?after=9007199254740991$/);
  act(() => {
    const agent = anAgent("one", null, { context_tokens: 1200 });
    socket.send({ kind: "agent_changed", agent });
  });
  const progress = talk().getByRole("note", { name: "Progress of 1 reader" });
  expect(progress.textContent).toContain("Context:");
});
