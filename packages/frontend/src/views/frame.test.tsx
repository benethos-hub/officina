import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { App } from "../App";
import {
  FakeServer,
  aFile,
  aHeldLine,
  aPoint,
  aPointPage,
  aPointQuestion,
  aProject,
  aQuestion,
  aRun,
  aThread,
  join,
  settle,
  tell,
} from "../live/fakeServer";
import { FakeSocket } from "../live/fakeSocket";
import {
  ATTACHED,
  NEW_PROJECT,
  attachmentsAddress,
  entriesFrom,
  entryAddress,
  notesAddress,
  pageOf,
  pointAddress,
  pointOfThread,
  userAddress,
} from "./address";

/** What makes a project one of the user who reads the page. */
const OWN = { owner: { id: "reader", name: "Reader" } };

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
  localStorage.clear();
  delete document.documentElement.dataset.colours;
});

async function open(address = "") {
  window.location.hash = address;
  render(<App />);
  await join();
}

function bar() {
  return within(screen.getByRole("navigation", { name: "Pages" }));
}

function page() {
  return within(screen.getByRole("main"));
}

test("each address leads to one page", () => {
  expect(pageOf("#/runs/a-1")).toEqual({ name: "run", id: "a-1" });
  expect(pageOf(pointAddress("a-1", 31))).toEqual({ name: "run", id: "a-1", point: 31 });
  expect(pageOf("#/threads/a")).toEqual({ name: "thread", id: "a" });
  expect(pageOf(pointOfThread("a", 7))).toEqual({ name: "thread", id: "a", point: 7 });
  expect(pageOf("#/projects/a")).toEqual({ name: "console", id: "a" });
  expect(pageOf("#/projects/a/threads")).toEqual({ name: "threads", id: "a", outside: false });
  expect(pageOf("#/projects/a/outside")).toEqual({ name: "threads", id: "a", outside: true });
  expect(pageOf("#/projects/a/memory")).toEqual({ name: "memory", id: "a" });
  expect(pageOf("#/projects/a/context")).toEqual({ name: "instructions", id: "a" });
  expect(pageOf(entryAddress("a", 7))).toEqual({ name: "memory", id: "a", entry: 7 });
  expect(pageOf(entriesFrom("a", "1-b"))).toEqual({ name: "memory", id: "a", from: "1-b" });
  expect(pageOf(notesAddress("a"))).toEqual({ name: "memory", id: "a", notes: true });
  const attached = { name: "attachments", id: "a" };
  expect(pageOf("#/projects/a/attachments")).toEqual({ ...attached, part: "files" });
  for (const part of ATTACHED) {
    expect(pageOf(attachmentsAddress("a", part))).toEqual({ ...attached, part });
  }
  expect(pageOf("#/projects/a/instructions")).toEqual({ name: "instructions", id: "a" });
  expect(pageOf("#/projects/a/skills")).toEqual({ name: "skills", id: "a" });
  expect(pageOf("#/projects/a/results")).toEqual({ name: "results", id: "a", part: "files" });
  expect(pageOf("#/projects/a/results/repository")).toEqual({
    name: "results",
    id: "a",
    part: "repository",
  });
  expect(pageOf("#/projects/a/results/files")).toEqual({ name: "unknown" });
  expect(pageOf("#/projects/a/settings")).toEqual({ name: "settings", id: "a" });
  // The memory had a card in the settings once.
  expect(pageOf("#/projects/a/settings/memory")).toEqual({ name: "memory", id: "a" });
  expect(pageOf("#/overview")).toEqual({ name: "overview" });
  expect(pageOf("#/waiting")).toEqual({ name: "waiting" });
  expect(pageOf("#/users")).toEqual({ name: "users" });
  expect(pageOf(userAddress("u-1"))).toEqual({ name: "user", id: "u-1" });
  expect(pageOf("#/sign-ins")).toEqual({ name: "sign-ins" });
  expect(pageOf("#/profile")).toEqual({ name: "profile" });
  const wrong = ["#/other", "#/runs/a/b", "#/runs/a/0", "#/waiting/a", "#/runs/<a>", "#/threads"];
  const long = "#/projects/a/memory/12345678901234567890";
  const parts = ["#/projects/a/attachments/3", "#/projects/a/attachments/other"];
  const deep = ["#/projects/a/3", "#/projects/a/memory/3/4", long, ...parts];
  const cards = ["#/projects/a/settings/other", "#/threads/a/settings/memory"];
  const others = [...wrong, "#/projects/a/other", "#/threads/a/settings", ...deep, ...cards];
  for (const address of others) {
    expect(pageOf(address)).toEqual({ name: "unknown" });
  }
  expect(pageOf("")).toEqual({ name: "overview" });
  expect(pageOf("#/")).toEqual({ name: "overview" });
});

test("an older address still leads to its page", () => {
  expect(pageOf("#/projects")).toEqual({ name: "overview" });
  expect(pageOf("#/consoles/a")).toEqual({ name: "console", id: "a" });
  expect(pageOf("#/projects/a/files")).toEqual({ name: "attachments", id: "a", part: "files" });
});

function links(part: { getAllByRole: (role: string) => HTMLElement[] }) {
  return part
    .getAllByRole("link")
    .map((link) => [link.textContent, link.getAttribute("href")]);
}

/** Go to another page of the interface that is open. */
async function go(address: string) {
  act(() => {
    window.location.hash = address;
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  });
  await settle();
}

test("the bar leads to the pages over all projects and counts what waits", async () => {
  server.gives.set("/api/projects", [aProject("parking")]);
  server.gives.set("/api/runs?at_work=true", [
    aRun("a", { state: "running", project_id: "parking" }),
    aRun("b", { state: "running" }),
  ]);
  server.gives.set("/api/waiting", [aQuestion("b")]);
  await open();
  expect(links(bar())).toEqual([
    ["Overview", "#/overview"],
    ["Waiting for you 1", "#/waiting"],
    ["Working now 2", "#/working"],
    ["All chats", "#/chats"],
  ]);
  expect(bar().getByRole("link", { name: "Overview" }).getAttribute("aria-current")).toBe(
    "page",
  );
  // Nobody opened a project in this browser yet.
  expect(screen.getByTitle("Change the project").textContent).toBe("?Choose a project");

  // A screen reader says when something waits, on every page.
  expect(screen.getByText("1 waits for you").getAttribute("role")).toBe("status");

  server.gives.set("/api/runs?at_work=true", []);
  server.gives.set("/api/waiting", []);
  await tell({ what: "run" });
  await tell({ what: "waiting" });
  expect(screen.queryByText("1 waits for you")).toBeNull();
  expect(links(bar()).map(([text]) => text)).toEqual([
    "Overview",
    "Waiting for you",
    "Working now",
    "All chats",
  ]);
});

test("the bar belongs to one project, also on a page above the projects", async () => {
  server.gives.set("/api/projects", [aProject("parking", OWN), aProject("trains", OWN)]);
  const atWork = ["a", "b", "c"].map((id) =>
    aRun(id, { project_id: id === "c" ? "trains" : "parking" }),
  );
  server.gives.set("/api/runs?at_work=true", atWork);
  server.gives.set("/api/waiting", [aQuestion("a", { project_id: "parking" })]);
  // A line that is held waits for a person as a question does.
  server.gives.set("/api/waiting/lines", [
    aHeldLine("cars"),
    aHeldLine("rails", { project_id: "trains" }),
  ]);
  await open("#/projects/parking/settings");
  const project = within(bar().getByRole("region", { name: "Project" }));
  expect(project.getByTitle("Change the project").textContent).toBe(
    "pparking2 wait for you, 2 work",
  );
  expect(bar().getByRole("link", { name: "Waiting for you 3" })).toBeTruthy();
  expect(document.title).toMatch(/^\(3\) /);
  expect(links(project)).toEqual([
    ["Console", "#/projects/parking"],
    ["Threads", "#/projects/parking/threads"],
    ["Context", "#/projects/parking/instructions"],
    ["Results", "#/projects/parking/results"],
    ["Settings", "#/projects/parking/settings"],
  ]);
  const settings = project.getByRole("link", { name: "Settings" });
  expect(settings.getAttribute("aria-current")).toBe("page");
  await go("#/waiting");
  expect(links(project)).toHaveLength(5);
  expect(project.getByTitle("Change the project").textContent).toContain("parking");
  expect(settings.getAttribute("aria-current")).toBeNull();
  // The browser keeps it.
  cleanup();
  await open("#/waiting");
  expect(screen.getByTitle("Change the project").textContent).toContain("parking");
});

/** The tabs of a row, the open one with a star. */
function row(name: string) {
  return within(page().getByRole("navigation", { name }))
    .getAllByRole("link")
    .map((tab) => `${tab.textContent}${tab.getAttribute("aria-current") === null ? "" : "*"}`);
}

/** Where Context leads in the bar and in the tabs. */
function waysToContext() {
  return screen
    .getAllByRole("link", { name: /^Context/ })
    .map((link) => link.getAttribute("href"));
}

/** The first row of the pages of a project while nothing waits, with one that is open. */
function firstRow(open: string) {
  const pages = ["Console", "Threads", "Context", "Results", "Settings"];
  return pages.map((one) => (one === open ? `${one}*` : one));
}

test("the pages with what the agents are given stand in a second row", async () => {
  server.gives.set("/api/projects", [aProject("parking")]);
  server.gives.set("/api/projects/parking", aProject("parking"));
  // What an agent saved is none of it.
  server.giveFiles("parking", [
    aFile("fees.csv"),
    aFile("plan.md"),
    aFile("report.docx", { run_id: "r" }),
  ]);
  const inUse = "/api/projects/parking/points?state=in_use&most=1";
  server.gives.set(inUse, aPointPage([aPoint(1), aPoint(2), aPoint(3)]));
  await open("#/projects/parking/attachments");
  expect(row("Pages of parking")).toEqual(firstRow("Context"));
  expect(row("Context of parking")).toEqual(["Instructions", "Memory 3", "Attachments 2*", "Skills"]);
  // The bar shows nothing of the second row.
  const context = bar().getByRole("link", { name: "Context" });
  expect(context.getAttribute("aria-current")).toBe("page");
  // It leads to the first of them, and so does the tab.
  const first = "#/projects/parking/instructions";
  expect(waysToContext()).toEqual([first, first]);
  await go(first);
  expect(row("Context of parking")).toEqual(["Instructions*", "Memory 3", "Attachments 2", "Skills"]);
  expect(row("Pages of parking")).toEqual(firstRow("Context"));
  expect(context.getAttribute("aria-current")).toBe("page");
  await go("#/projects/parking/settings");
  expect(row("Pages of parking")).toEqual(firstRow("Settings"));
  expect(page().queryByRole("navigation", { name: "Context of parking" })).toBeNull();
  expect(context.getAttribute("aria-current")).toBeNull();
});

test("a mark shows the way to what waits in the memory", async () => {
  server.gives.set("/api/projects", [aProject("parking")]);
  server.gives.set("/api/projects/parking", aProject("parking"));
  const inParking = { project_id: "parking" };
  const asked = (id: number) => ({ ...aPoint(id), entries: [] });
  // A question can be on several points. It counts once, as everywhere.
  server.gives.set("/api/waiting/points", [
    aPointQuestion([asked(1), asked(2)], inParking),
    aPointQuestion([asked(3)], inParking),
    aPointQuestion([asked(4)], { project_id: "trains" }),
  ]);
  // A question of an agent waits in the console and in its thread.
  server.gives.set("/api/waiting", [aQuestion("a", inParking)]);
  await open("#/projects/parking/attachments");
  const pages = ["Console", "Threads", "Context 2*", "Results", "Settings"];
  expect(row("Pages of parking")).toEqual(pages);
  expect(row("Context of parking")).toEqual(["Instructions", "Memory 2", "Attachments*", "Skills"]);
  // The mark says that something waits, so Context leads there.
  const memory = "#/projects/parking/memory";
  expect(waysToContext()).toEqual([memory, memory]);
  const marks = screen.getAllByText("2").map((one) => [one.className, one.closest("a")?.title]);
  expect(marks).toEqual([
    ["count wait", "Context of the project, 2 wait for you"],
    ["count wait", "2 wait for you"],
    ["count wait", "2 wait for you"],
  ]);
  server.gives.set("/api/waiting/points", []);
  await tell({ what: "memory", project_id: "parking" });
  expect(screen.queryByText("2")).toBeNull();
  expect(bar().getByRole("link", { name: "Context" }).title).toBe("Context of the project");
  expect(waysToContext()).not.toContain(memory);
});

test("the menu of the bar changes the project", async () => {
  server.gives.set("/api/projects", [aProject("parking", OWN), aProject("trains", OWN)]);
  server.gives.set("/api/waiting", [aQuestion("a", { project_id: "trains" })]);
  await open("#/projects/parking");
  fireEvent.click(screen.getByTitle("Change the project"));
  const menu = within(screen.getByRole("group", { name: "Change the project" }));
  expect(links(menu)).toEqual([
    ["parking", "#/projects/parking"],
    ["trains", "#/projects/trains"],
    ["All projects", "#/overview"],
    ["New project", "#/overview/new"],
  ]);
  expect(menu.getByRole("link", { name: "parking" }).getAttribute("aria-current")).toBe(
    "true",
  );
  expect(menu.getByTitle("Something waits for you").closest("a")?.textContent).toBe(
    "trains",
  );
  fireEvent.change(menu.getByLabelText("Find a project"), { target: { value: "TR" } });
  expect(links(menu).map(([text]) => text)).toEqual(["trains", "All projects", "New project"]);
  fireEvent.change(menu.getByLabelText("Find a project"), { target: { value: "x" } });
  expect(menu.getByText("No project fits.")).toBeTruthy();
});

test("the menu and the bar say whose a project is when it is not the own one", async () => {
  const bo = { id: "u2", name: "Bo" };
  const ofBo = aProject("cars-of-bo", { name: "cars", owner: bo });
  server.gives.set("/api/projects", [aProject("cars", OWN), ofBo]);
  await open("#/projects/cars-of-bo");
  const button = screen.getByTitle("Change the project");
  expect(button.textContent).toContain("cars, of Bo");
  fireEvent.click(button);
  const menu = within(screen.getByRole("group", { name: "Change the project" }));
  expect(links(menu).slice(0, 2)).toEqual([
    ["cars", "#/projects/cars"],
    ["cars, of Bo", "#/projects/cars-of-bo"],
  ]);
});

test("a thread and a run belong to the threads of their project in the bar", async () => {
  server.gives.set("/api/projects", [aProject("parking")]);
  server.gives.set("/api/runs/a", aRun("a", { project_id: "parking", thread_id: "t" }));
  server.gives.set("/api/runs/b", aRun("b", { project_id: null, project: null }));
  await open("#/runs/a");
  const threads = bar().getByRole("link", { name: "Threads" });
  expect(threads.getAttribute("aria-current")).toBe("page");
  await go("#/runs/b");
  // The bar keeps the project. The run belongs to a chat.
  expect(bar().getByRole("link", { name: "Threads" }).getAttribute("aria-current")).toBeNull();
});

test("a run of the coordinator belongs to the console of its project", async () => {
  server.gives.set("/api/projects", [aProject("parking")]);
  server.gives.set("/api/projects/parking", aProject("parking"));
  const inProject = { project_id: "parking", project: "parking" };
  const ofConsole = { thread_id: "talk", thread: "Console", place: 3 };
  server.gives.set("/api/runs/a", aRun("a", { ...inProject, ...ofConsole }));
  server.gives.set("/api/threads/talk", aThread("talk", { kind: "console" }));
  const isOpen = (name: string) => bar().getByRole("link", { name }).getAttribute("aria-current");
  await open("#/runs/a");
  const path = screen.getByRole("navigation", { name: "Path" });
  expect(path.textContent).toBe("Overview / parking / Console / Run 3");
  expect([isOpen("Console"), isOpen("Threads")]).toEqual(["page", null]);
  // The thread of the coordinator has no page of its own. It shows the console.
  await go("#/threads/talk");
  expect(page().getByRole("heading", { level: 1 }).textContent).toBe("parking");
  expect([isOpen("Console"), isOpen("Threads")]).toEqual(["page", null]);
});

test("the bar is made narrow and the browser keeps it", async () => {
  await open();
  const whole = () => screen.getByRole("complementary");
  expect(whole().className).toBe("side");
  fireEvent.click(screen.getByRole("button", { name: "Make the bar narrow" }));
  expect(whole().className).toBe("side narrow");
  cleanup();
  await open();
  expect(whole().className).toBe("side narrow");
  fireEvent.click(screen.getByRole("button", { name: "Make the bar wide" }));
  expect(whole().className).toBe("side");
});

test("a small window makes the bar narrow, and a person can still widen it", async () => {
  const size = { matches: true, addEventListener: vi.fn(), removeEventListener: vi.fn() };
  vi.stubGlobal("matchMedia", () => size);
  await open();
  const whole = () => screen.getByRole("complementary");
  expect(whole().className).toBe("side narrow");
  fireEvent.click(screen.getByRole("button", { name: "Make the bar wide" }));
  expect(whole().className).toBe("side");
  cleanup();
  await open();
  expect(whole().className).toBe("side");
  // A window with room has a choice of its own.
  cleanup();
  size.matches = false;
  await open();
  fireEvent.click(screen.getByRole("button", { name: "Make the bar narrow" }));
  expect(whole().className).toBe("side narrow");
});

test("the tab of the browser counts what waits for a person", async () => {
  server.gives.set("/api/waiting", [aQuestion("a"), aQuestion("b")]);
  await open();
  expect(document.title).toBe("(2) Overview - Officina");
  server.gives.set("/api/waiting", []);
  await tell({ what: "waiting" });
  expect(document.title).toBe("Overview - Officina");
  await go("#/working");
  expect(document.title).toBe("Working now - Officina");
});

test("the bar marks the page that is open, also after a reload", async () => {
  await open("#/working");
  expect(bar().getByRole("link", { name: "Working now" }).getAttribute("aria-current")).toBe(
    "page",
  );
  expect(page().getByRole("heading", { level: 1 }).textContent).toBe("Working now");
});

test("an address that leads nowhere says so under a heading, with a way back", async () => {
  await open("#/nothing-here");
  expect(page().getByRole("heading", { level: 1 }).textContent).toBe("No such page");
  expect(page().getByRole("alert").textContent).toBe("There is no page with this address.");
  expect(document.title).toBe("No such page - Officina");
  const way = within(page().getByRole("navigation", { name: "Path" }));
  expect(way.getByRole("link", { name: "Overview" }).getAttribute("href")).toBe("#/overview");
  await go("#/threads/none");
  expect(page().getByRole("heading", { level: 1 }).textContent).toBe("No such thread");
  expect(document.title).toBe("No such thread - Officina");
});

test("a page that cannot be shown says so and leaves the bar", async () => {
  const said = vi.spyOn(console, "error").mockImplementation(() => undefined);
  // A chat without its texts, as no server gives it.
  server.gives.set("/api/chats/c1", { id: "c1", title: "Tables" });
  await open("#/chats/c1");
  const heading = () => page().getByRole("heading", { level: 1 }).textContent;
  expect(heading()).toBe("This page could not be shown");
  expect(page().getByRole("alert").textContent).toContain("Load it again");
  const way = within(page().getByRole("navigation", { name: "Path" }));
  expect(way.getByRole("link", { name: "Overview" }).getAttribute("href")).toBe("#/overview");
  expect(bar().getByRole("link", { name: "Working now" })).toBeTruthy();
  // The next page begins anew.
  await go("#/working");
  expect(heading()).toBe("Working now");
  said.mockRestore();
});

test("a lost connection is shown and the lists stay", async () => {
  server.gives.set("/api/runs?at_work=true", [aRun("a", { state: "running" })]);
  await open("#/working");
  expect(screen.getByTitle("Connected to the server").getAttribute("role")).toBe("status");
  const link = page().getByRole("link");
  expect(link.getAttribute("href")).toBe("#/runs/a");
  expect(link.textContent).toContain("thread fees, run 1");
  act(() => {
    FakeSocket.to("/api/live/changes").end(1006);
  });
  expect(screen.getByTitle("Not connected to the server").getAttribute("role")).toBe(
    "status",
  );
  expect(page().getByRole("link")).toBe(link);
});

test("the title of a page takes the focus when a person comes from another one", async () => {
  server.gives.set("/api/projects/parking", aProject("parking"));
  server.giveFiles("parking", []);
  const title = () => page().getByRole("heading", { level: 1 });
  await open("#/waiting");
  // The browser begins with the first page of all.
  expect(document.activeElement).toBe(document.body);
  bar().getByRole("link", { name: "Working now" }).focus();
  await go("#/working");
  expect(document.activeElement).toBe(title());

  // The pages of a project have one title. What is read aloud tells them apart.
  await go("#/projects/parking/attachments");
  expect(document.activeElement).toBe(title());
  expect(title().textContent).toBe("parking");
  expect(title().getAttribute("aria-label")).toBe("Files of parking");

  // A form that is open from the start has its first field.
  await go(NEW_PROJECT);
  expect(document.activeElement).toBe(page().getByLabelText("Name"));
});

test("a page that loads for long leaves the focus where a person went", async () => {
  await open("#/waiting");
  // The page finds no project at first.
  await go("#/projects/parking/attachments");
  fireEvent.click(screen.getByTitle("Search"));
  const search = screen.getByRole("searchbox", { name: "Search" });
  expect(document.activeElement).toBe(search);
  server.gives.set("/api/projects/parking", aProject("parking"));
  server.giveFiles("parking", []);
  await tell({ what: "project", project_id: "parking" });
  expect(page().getByRole("heading", { level: 1 }).textContent).toBe("parking");
  expect(document.activeElement).toBe(search);
});

test("the first stop of the Tab key leads past the bar", async () => {
  await open("#/waiting");
  const [first] = document.querySelectorAll<HTMLElement>("a, button");
  expect(first?.textContent).toBe("Go to the page");
  if (first !== undefined) fireEvent.click(first);
  expect(document.activeElement).toBe(page().getByRole("heading", { level: 1 }));
});

test("an address without a page is said", async () => {
  await open("#/other");
  expect(page().getByRole("alert").textContent).toContain("no page");
});

test("a run of a thread names the way to it", async () => {
  server.gives.set(
    "/api/runs/a",
    aRun("a", {
      thread_id: "t",
      place: 2,
      thread: "Count cars",
      project_id: "p",
      project: "parking",
    }),
  );
  await open("#/runs/a");
  const path = screen.getByRole("navigation", { name: "Path" });
  expect(path.textContent).toBe("Overview / parking / Threads / Count cars / Run 2");
  const ways = within(path)
    .getAllByRole("link")
    .map((link) => link.getAttribute("href"));
  expect(ways).toEqual([
    "#/overview",
    "#/projects/p",
    "#/projects/p/threads",
    "#/threads/t",
  ]);
});

test("the menu of the account holds the colours and the browser keeps the choice", async () => {
  await open();
  const entry = (name: string | RegExp) =>
    screen.getByRole<HTMLButtonElement>("button", { name });
  fireEvent.click(screen.getByTitle("Account"));
  expect(entry("As the system").getAttribute("aria-pressed")).toBe("true");
  fireEvent.click(entry("Dark"));
  expect(document.documentElement.dataset.colours).toBe("dark");
  expect(screen.queryByRole("group", { name: "Account" })).toBeNull();
  cleanup();
  render(<App />);
  fireEvent.click(screen.getByTitle("Account"));
  expect(entry("Dark").getAttribute("aria-pressed")).toBe("true");
  fireEvent.click(entry("As the system"));
  expect(document.documentElement.dataset.colours).toBeUndefined();
});
