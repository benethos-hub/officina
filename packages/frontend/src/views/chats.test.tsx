import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { App } from "../App";
import { dayBegan } from "../live/chats";
import { FakeServer, aChat, aChatPage, join, settle, tell } from "../live/fakeServer";
import { CHATS, NEW_CHAT, OVERVIEW, chatAddress, pageOf } from "./address";

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

const PATH = "/api/chats";
const TABLE = aChat("c1", { title: "Which libraries write a table file?" });
const REMINDER = aChat("c2", {
  title: "Wording of a reminder for an open invoice",
  last_text_at: "2025-12-12T08:00:00Z",
});

async function open(address: string) {
  window.location.hash = address;
  render(<App />);
  await join();
}

function page() {
  return within(screen.getByRole("main"));
}

function bar() {
  return within(screen.getByRole("navigation", { name: "Pages" }));
}

/** Some chats with numbers that begin at one. */
function many(count: number) {
  return Array.from({ length: count }, (_, index) => aChat(`m${String(index + 1)}`));
}

test("the chats have addresses of their own", () => {
  expect(pageOf(CHATS)).toEqual({ name: "chats" });
  expect(pageOf(NEW_CHAT)).toEqual({ name: "new-chat" });
  expect(pageOf(chatAddress("c1"))).toEqual({ name: "chat", id: "c1" });
  expect(pageOf("#/chats/c1/files")).toEqual({ name: "unknown" });
});

test("a person picks the chats that others have shared with them", async () => {
  const counts = { by_whose: { own: 1, shared: 1 } };
  server.gives.set(PATH, aChatPage([TABLE], counts));
  await open(CHATS);
  const picks = within(page().getByRole("group", { name: "Whose chats" }));
  expect(picks.getByRole("button", { name: "Yours 1" }).getAttribute("aria-pressed")).toBe(
    "true",
  );
  expect(server.asked.some((path) => path.includes("whose="))).toBe(false);
  const kim = { id: "u2", name: "Kim" };
  const theirs = aChat("c3", { title: "Tide tables", opened_by_user: kim });
  server.gives.set(`${PATH}?whose=shared`, aChatPage([theirs], counts));
  fireEvent.click(picks.getByRole("button", { name: "Shared with you 1" }));
  await settle();
  expect(server.asked.at(-1)).toMatch(/\?whose=shared&/);
  const row = page().getByRole("link", { name: /Tide tables/ });
  expect(row.textContent).toContain("A chat of Kim");
});

test("the page says so when nobody has shared a chat", async () => {
  server.gives.set(PATH, aChatPage([]));
  server.gives.set(`${PATH}?whose=shared`, aChatPage([]));
  await open(CHATS);
  fireEvent.click(page().getByRole("button", { name: "Shared with you 0" }));
  await settle();
  expect(page().getByText("Nobody has shared a chat with you.")).toBeTruthy();
});

test("the day of a person begins at their midnight", () => {
  const began = new Date(dayBegan(new Date(2026, 11, 30, 9, 15)));
  expect([began.getFullYear(), began.getMonth(), began.getDate()]).toEqual([2026, 11, 30]);
  expect([began.getHours(), began.getMinutes(), began.getSeconds()]).toEqual([0, 0, 0]);
});

test("the bar lists the newest chats and leads to a new one and to all", async () => {
  server.gives.set(PATH, aChatPage([TABLE, REMINDER]));
  await open(OVERVIEW);
  const chats = within(bar().getByRole("region", { name: "Chats" }));
  expect(chats.getAllByRole("link").map((link) => link.textContent)).toEqual([
    TABLE.title,
    REMINDER.title,
    "All chats",
  ]);
  expect(chats.getByRole("link", { name: TABLE.title }).getAttribute("href")).toBe(
    chatAddress("c1"),
  );
  expect(chats.getByRole("link", { name: "All chats" }).getAttribute("href")).toBe(CHATS);
  expect(server.asked).toContain(`${PATH}?most=5`);
  fireEvent.click(chats.getByRole("button", { name: "New chat" }));
  expect(window.location.hash).toBe(NEW_CHAT);
});

test("the bar marks the list of the chats when it is open", async () => {
  server.gives.set(PATH, aChatPage([TABLE]));
  await open(CHATS);
  expect(bar().getByRole("link", { name: "All chats" }).getAttribute("aria-current")).toBe(
    "page",
  );
  expect(bar().getByRole("link", { name: TABLE.title }).getAttribute("aria-current")).toBeNull();
});

test("a list of chats that cannot be loaded is said in the bar and on the overview", async () => {
  server.gives.delete(PATH);
  await open(OVERVIEW);
  const inBar = within(bar().getByRole("region", { name: "Chats" }));
  expect(inBar.getByRole("alert").textContent).toContain("could not be loaded");
  expect(inBar.getByRole("link", { name: "All chats" })).toBeTruthy();
  expect(page().getByRole("alert").textContent).toContain("could not be loaded");
  expect(page().queryByRole("heading", { name: "Recent chats" })).toBeNull();
  expect(page().getByRole("link", { name: "New chat" }).getAttribute("href")).toBe(NEW_CHAT);
});

test("the overview shows the newest chats and the way to a new one", async () => {
  server.gives.set(PATH, aChatPage(many(8), { by_age: { every: 8, today: 2, week: 5, older: 3 } }));
  await open(OVERVIEW);
  expect(page().getByRole("link", { name: "New chat" }).getAttribute("href")).toBe(NEW_CHAT);
  const part = within(page().getByRole("region", { name: "Recent chats" }));
  const rows = within(part.getByRole("list", { name: "Chats" })).getAllByRole("link");
  expect(rows).toHaveLength(6);
  expect(rows[0]?.getAttribute("href")).toBe(chatAddress("m1"));
  expect(part.getByRole("link", { name: "All chats" }).getAttribute("href")).toBe(CHATS);
  expect(part.getByRole("button", { name: "Last 7 days 5" })).toBeTruthy();
});

test("the overview says so when there is no chat yet", async () => {
  server.gives.set(PATH, aChatPage([]));
  await open(OVERVIEW);
  const part = within(page().getByRole("region", { name: "Recent chats" }));
  expect(part.getByText("There is no chat yet.")).toBeTruthy();
  expect(part.queryByRole("searchbox")).toBeNull();
});

test("the page lists every chat with the time of its newest text", async () => {
  server.gives.set(PATH, aChatPage([TABLE, REMINDER]));
  await open(CHATS);
  expect(document.title).toBe("Chats - Officina");
  expect(page().getByRole("link", { name: "New chat" }).getAttribute("href")).toBe(NEW_CHAT);
  const rows = within(page().getByRole("list", { name: "Chats" })).getAllByRole("link");
  expect(rows.map((row) => row.getAttribute("href"))).toEqual([
    chatAddress("c1"),
    chatAddress("c2"),
  ]);
  expect(within(rows[1] as HTMLElement).getByText(REMINDER.title)).toBeTruthy();
  expect(rows[1]?.querySelector("time")?.getAttribute("datetime")).toBe(REMINDER.last_text_at);
});

test("the server filters the chats by the day of the person and by words", async () => {
  const counts = { every: 2, today: 1, week: 1, older: 1 };
  server.gives.set(PATH, aChatPage([TABLE, REMINDER], { by_age: counts }));
  server.gives.set(`${PATH}?age=older`, aChatPage([REMINDER], { by_age: counts }));
  server.gives.set(`${PATH}?title=tab`, aChatPage([TABLE], { by_age: { ...counts, every: 1 } }));
  server.gives.set(`${PATH}?title=nothing`, aChatPage([], { by_age: { ...counts, every: 0 } }));
  await open(CHATS);
  const began = new URLSearchParams({ day_began: dayBegan() }).toString();
  expect(server.asked.some((path) => path.includes(began))).toBe(true);

  fireEvent.click(page().getByRole("button", { name: "Older 1" }));
  await settle();
  expect(page().getAllByRole("listitem")).toHaveLength(1);
  expect(page().getByRole("link", { name: new RegExp(REMINDER.title) })).toBeTruthy();
  expect(server.asked.some((path) => path.startsWith(`${PATH}?age=older&day_began=`))).toBe(true);

  fireEvent.click(page().getByRole("button", { name: "All 2" }));
  fireEvent.change(page().getByRole("searchbox", { name: "Find a chat" }), {
    target: { value: " tab " },
  });
  await settle();
  expect(page().getAllByRole("listitem")).toHaveLength(1);
  expect(page().getByRole("link", { name: new RegExp("table file") })).toBeTruthy();

  fireEvent.change(page().getByRole("searchbox", { name: "Find a chat" }), {
    target: { value: "nothing" },
  });
  await settle();
  expect(page().getByText("No chat fits.")).toBeTruthy();
});

test("a long list of chats comes in parts", async () => {
  server.gives.set(PATH, aChatPage(many(45)));
  await open(CHATS);
  expect(page().getAllByRole("listitem")).toHaveLength(20);
  expect(page().getByText(/20 of 45/)).toBeTruthy();
  fireEvent.click(page().getByRole("button", { name: "Show more" }));
  await settle();
  expect(page().getAllByRole("listitem")).toHaveLength(40);
});

test("a text in a chat brings the lists up to date", async () => {
  server.gives.set(PATH, aChatPage([REMINDER]));
  await open(CHATS);
  server.gives.set(PATH, aChatPage([TABLE, REMINDER]));
  await tell({ what: "run", run_id: "r1" });
  expect(page().getAllByRole("listitem")).toHaveLength(2);
  expect(bar().getByRole("link", { name: TABLE.title })).toBeTruthy();
});
