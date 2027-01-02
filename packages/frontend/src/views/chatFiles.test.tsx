import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Chat, FileOfText, RunOfThread } from "../api/types";
import { App } from "../App";
import { FakeServer, aChatPage, aRunOf, join, settle } from "../live/fakeServer";
import { NEW_CHAT, chatAddress } from "./address";
import { freeName, nameFor } from "./heldFiles";

let server: FakeServer;
/** The addresses of small pictures that the page gave back. */
const revoked = vi.fn();

beforeEach(() => {
  server = new FakeServer();
  server.gives.set("/api/chats", aChatPage([]));
  URL.createObjectURL = () => "blob:picture";
  revoked.mockClear();
  URL.revokeObjectURL = revoked;
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

const PATH = "/api/chats/c1";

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

function aFile(id: string, name: string, kind: string, size: number): FileOfText {
  return { id, name, version: 1, kind, size, named_before: null };
}

function give(runs: RunOfThread[]) {
  const chat: Chat = {
    id: "c1",
    title: "Tables",
    opened_at: "2026-01-02T03:04:05Z",
    opened_by_user: null,
    access: "owner",
    runs,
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

/** The server takes a file under this name and gives it this id. */
function takes(name: string, id: string) {
  server.answers.set(`/api/files/${name}`, { status: 201, body: { id } });
}

async function pick(...files: File[]) {
  fireEvent.change(page().getByLabelText("Files to add"), { target: { files } });
  await settle();
}

function held() {
  return within(page().getByRole("list", { name: "Files that go with the text" }));
}

async function write(text: string) {
  fireEvent.change(page().getByRole("textbox", { name: "Your message" }), {
    target: { value: text },
  });
  fireEvent.click(page().getByRole("button", { name: "Send" }));
  await settle();
}

test("a file goes to the server before its text, and the text names it", async () => {
  give([aText(1)]);
  takes("fees.csv", "f1");
  await open();
  const file = new File(["a;b"], "fees.csv", { type: "text/csv" });
  await pick(file);
  expect(server.sent).toEqual([{ method: "POST", path: "/api/files/fees.csv", body: file }]);
  expect(held().getByText("fees.csv")).toBeTruthy();
  expect(held().getByText("3 bytes")).toBeTruthy();
  await write("What does this table say?");
  expect(server.sent[1]).toEqual({
    method: "POST",
    path: `${PATH}/runs`,
    body: { text: "What does this table say?", attachments: ["f1"] },
  });
  expect(page().queryByRole("list", { name: "Files that go with the text" })).toBeNull();
});

test("a new chat begins with a text and its files", async () => {
  takes("fees.csv", "f1");
  server.answers.set("/api/chats", { status: 201, body: { id: "c1" } });
  give([aText(1)]);
  await open(NEW_CHAT);
  await pick(new File(["a;b"], "fees.csv"));
  await write("Read it.");
  expect(server.sent[1]?.body).toEqual({ text: "Read it.", attachments: ["f1"] });
  expect(window.location.hash).toBe(chatAddress("c1"));
});

test("a name is brought into the form that the server takes", async () => {
  give([]);
  takes("Fees-of-Maerz.csv", "f1");
  await open();
  await pick(new File(["x"], "Fees of März.csv"));
  expect(server.sent[0]?.path).toBe("/api/files/Fees-of-Maerz.csv");
  expect(held().getByText("Fees-of-Maerz.csv")).toBeTruthy();
});

test("a picture from the clipboard gets a name with the time", () => {
  const at = new Date(2026, 11, 30, 9, 15);
  const pasted = new File(["x"], "image.png", { type: "image/png" });
  expect(nameFor(pasted, at)).toBe("picture-2026-12-30-0915.png");
  expect(nameFor(new File(["x"], "", { type: "image/jpeg" }), at)).toBe(
    "picture-2026-12-30-0915.jpg",
  );
  expect(nameFor(new File(["x"], "chart.png", { type: "image/png" }), at)).toBe("chart.png");
  expect(freeName("a.png", [])).toBe("a.png");
  expect(freeName("a.png", ["a.png", "a-2.png"])).toBe("a-3.png");
});

test("two files with one name get two names", async () => {
  give([]);
  takes("a.txt", "f1");
  takes("a-2.txt", "f2");
  await open();
  await pick(new File(["x"], "a.txt"), new File(["y"], "a.txt"));
  expect(server.sent.map((one) => one.path)).toEqual(["/api/files/a.txt", "/api/files/a-2.txt"]);
  await write("Both.");
  expect(server.sent[2]?.body).toEqual({ text: "Both.", attachments: ["f1", "f2"] });
});

test("a picture shows small at the field", async () => {
  give([]);
  takes("chart.png", "f1");
  await open();
  await pick(new File(["x"], "chart.png", { type: "image/png" }));
  expect(held().getByRole("listitem").querySelector("img")?.getAttribute("src")).toBe(
    "blob:picture",
  );
  fireEvent.click(held().getByRole("button", { name: "Take chart.png away" }));
  await settle();
  expect(revoked).toHaveBeenCalledWith("blob:picture");
});

test("a file that the server refuses holds the text until it is taken away", async () => {
  give([aText(1)]);
  server.answers.set("/api/files/film.mp4", { status: 413 });
  await open();
  await pick(new File(["x"], "film.mp4"));
  expect(held().getByText(/The server takes no file of this size/)).toBeTruthy();
  await write("Look at it.");
  expect(server.sent).toHaveLength(1);
  expect(page().getByRole("status").textContent).toBe(
    "film.mp4 cannot go along. Take it away, then send.",
  );
  fireEvent.click(held().getByRole("button", { name: "Take film.mp4 away" }));
  fireEvent.click(page().getByRole("button", { name: "Send" }));
  await settle();
  expect(server.sent[1]?.body).toEqual({ text: "Look at it." });
});

test("a file that is too large stays here, and its card says the size once", async () => {
  give([]);
  await open();
  const film = new File(["x"], "film.zip");
  Object.defineProperty(film, "size", { value: 22_000_000 });
  await pick(film);
  expect(held().getByText("22 MB. A file has at most 20 MB.")).toBeTruthy();
  expect(server.sent).toHaveLength(0);
  expect(page().getByRole<HTMLButtonElement>("button", { name: "Send" }).disabled).toBe(true);
});

test("a file without an ending and an eleventh file do not go to the server", async () => {
  give([]);
  for (let number = 1; number <= 10; number += 1) {
    takes(`f${String(number)}.txt`, `f${String(number)}`);
  }
  await open();
  await pick(new File(["x"], "Makefile"));
  expect(held().getByText(/Its name has no ending, such as \.pdf\./)).toBeTruthy();
  expect(server.sent).toHaveLength(0);
  fireEvent.click(held().getByRole("button", { name: "Take Makefile away" }));
  await pick(
    ...Array.from({ length: 11 }, (_, index) => new File(["x"], `f${String(index + 1)}.txt`)),
  );
  expect(server.sent).toHaveLength(10);
  expect(held().getByText(/At most 10 files go with a text\./)).toBeTruthy();
});

test("a file that is taken away is removed at the server", async () => {
  give([]);
  takes("fees.csv", "f1");
  await open();
  await pick(new File(["x"], "fees.csv"));
  fireEvent.click(held().getByRole("button", { name: "Take fees.csv away" }));
  await settle();
  expect(server.sent[1]).toEqual({ method: "DELETE", path: "/api/files/f1", body: undefined });
  expect(page().queryByRole("list", { name: "Files that go with the text" })).toBeNull();
});

test("the talk shows the files of a text as cards", async () => {
  const chart = aFile("f1", "chart.png", "image/png", 2_000);
  const sheet = aFile("f2", "fees.xlsx", "application/zip", 9_000);
  give([aText(1, { attachments: [chart, sheet] })]);
  await open();
  const cards = within(page().getByRole("group", { name: "Files that went with the text" }));
  expect(cards.getByText("chart.png")).toBeTruthy();
  expect(cards.getByRole("link", { name: "Download fees.xlsx" }).getAttribute("href")).toBe(
    "/api/files/f2/content",
  );
  expect(cards.queryByRole("button", { name: "Preview fees.xlsx" })).toBeNull();
  const small = cards.getByText("chart.png").closest("li")?.querySelector("img");
  expect(small?.getAttribute("src")).toBe("/api/files/f1/content");

  fireEvent.click(cards.getByRole("button", { name: "Preview chart.png" }));
  const large = screen.getByRole("dialog", { name: "Preview of chart.png" });
  expect(large.querySelector("img")?.getAttribute("src")).toBe("/api/files/f1/content");
  fireEvent.keyDown(large, { key: "Escape" });
  expect(screen.queryByRole("dialog")).toBeNull();
});
