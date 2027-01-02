// Every page of a project and of a chat, as its owner, a writer and a reader see it. The
// lists say what each of them can press or fill in. A link leads to another page, so it is
// not counted.

import { act, cleanup, fireEvent, render } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Thread } from "../api/types";
import { App } from "../App";
import {
  FakeServer,
  aChat,
  aChatPage,
  aCheckedResult,
  aFile,
  aHeldLine,
  aMissingResult,
  aPausedAgent,
  aPoint,
  aPointPage,
  aPointQuestion,
  aProject,
  aQuestion,
  aRun,
  aRunOf,
  aSkill,
  aSkillList,
  aThread,
  aThreadInPage,
  aThreadPage,
  aWaitingPause,
  anAgent,
  anArchive,
  join,
  settle,
  someSettings,
} from "../live/fakeServer";
import { FakeSocket } from "../live/fakeSocket";
import { UserContext } from "../live/session";
import type { Access } from "./access";

const ADA = { id: "user-1", name: "Ada" };
const BO = { id: "user-2", name: "Bo" };
const CY = { id: "user-3", name: "Cy" };
const AT = "2026-01-02T03:04:05Z";
const WAYS = { project_id: "parking", project: "parking" };
const COMMAND = { step: 2, call_id: "call", command: "rm -r build", reason: "It removes." };
const OF_CHAT = { thread_id: "c1", project_id: null, project: null };

let server: FakeServer;

function set(path: string, value: unknown) {
  server.gives.set(path, value);
}

function giveThreads() {
  const threads = [
    aThread("cars"),
    aThread("done", { state: "closed" }),
    aThread("talk", { kind: "console", title: "Console" }),
  ];
  set("/api/projects/parking/threads", threads);
  for (const thread of threads) set(`/api/threads/${thread.id}`, thread);
  const page = aThreadPage([aThreadInPage("cars")]);
  set("/api/projects/parking/threads/page", page);
  for (const state of ["waiting", "working", "open"]) {
    set(`/api/projects/parking/threads/page?state=${state}`, page);
  }
  const working = aRunOf("cars", 1, { state: "running" });
  set("/api/threads/cars/runs", [working]);
  set("/api/threads/done/runs", [aRunOf("done", 1, { state: "finished", answer: "Nine." })]);
  set("/api/threads/talk/runs", [aRunOf("talk", 1, { state: "finished", answer: "Done." })]);
  set("/api/runs/cars-1", working);
  set("/api/runs/one", aRun("one", { state: "running", thread_id: "cars" }));
}

/** A thread whose second run failed and holds the line. The work of the first is left. */
function giveHeld() {
  const result = { state: "not_requested", taken: true, commit: null, start_branch: null };
  const thread = aThread("held", {
    held_by: "held-2",
    held_for: "failure",
    result: result as Thread["result"],
  });
  set("/api/threads/held", thread);
  set("/api/threads/held/runs", [
    aRunOf("held", 1, {
      state: "finished",
      branch: "work/held",
      commit: "0123456789",
      messages_not_taken: ["Use euros."],
    }),
    aRunOf("held", 2, { state: "failed" }),
    aRunOf("held", 3, { state: "waiting", began: false }),
  ]);
}

/**
 * The lists of what waits, as the server gives them to one with that access. A command and
 * a point of the memory are for the owner. Who only reads gets nothing.
 */
function giveWaiting(access: Access) {
  const owns = access === "owner";
  const acts = access !== "read";
  const question = aQuestion("cars-1", { ...WAYS, thread_id: "cars", thread: "Count cars" });
  const command = { ...question, agent_id: "b", question: null, command: COMMAND };
  const offered = {
    ...aPoint(7, { state: "offered" }),
    for_person: true,
    took_place_of: [],
    work_missing: null,
    question: null,
    against: null,
    against_instructions: false,
    original_removed: false,
    created_at: AT,
    steps: [],
    entries: [],
  };
  const given = (list: unknown[]) => (acts ? list : []);
  for (const of of ["", "?project=parking"]) {
    set(`/api/waiting${of}`, given(owns ? [question, command] : [question]));
    set(`/api/waiting/points${of}`, owns ? [aPointQuestion([offered])] : []);
  }
  set("/api/waiting/lines?project=parking", given([aHeldLine("cars")]));
  const results = [aCheckedResult("fees"), aMissingResult("gone")];
  set("/api/waiting/results?project=parking", given(results));
  set("/api/waiting/pauses?project=parking", given([aWaitingPause("cars-1", WAYS)]));
}

function giveMemory() {
  const entry = aPoint(5, { level: "project", line: "Prices." });
  const note = aPoint(8, { level: "thread", kind: "note", text: "Look at the fees." });
  const points = "/api/projects/parking/points";
  const byState = { in_use: 1, offered: 1, left_out: 0, out_of_date: 0, blocked: 0 };
  set(`${points}?state=in_use`, aPointPage([entry], { by_state: byState }));
  const offered = aPoint(7, { level: "project", state: "offered", line: "Fees.", for_person: true });
  set(`${points}?state=offered`, aPointPage([offered], { by_state: byState }));
  set(`${points}?pinned=true&most=1`, aPointPage([], { pinned_characters: 100 }));
  set("/api/projects/parking/notes", [note]);
  set("/api/projects/parking/memory/archive", anArchive({ full: true }));
  set("/api/points/5", { ...entry, originals: [], entries: [] });
  set("/api/points/7", { ...offered, originals: [], entries: [] });
  set("/api/points/8", { ...note, originals: [], entries: [] });
}

function giveFiles() {
  const made = { run_id: "cars-1", thread_id: "cars", thread: "Count cars" };
  server.giveFiles("parking", [aFile("plan.csv"), aFile("report.md", made)]);
  const removed = {
    id: "r1",
    name: "old.csv",
    kind: "text/csv",
    size: 10,
    versions: 1,
    removed_at: AT,
    removed_by: "person",
    removed_by_user: ADA,
    gone_at: AT,
    name_taken: false,
  };
  for (const side of ["attachments", "results"]) {
    const files = [{ ...removed, belongs_to: side }];
    set(`/api/projects/parking/removed-files?belongs_to=${side}`, {
      files,
      total: 1,
      more: false,
    });
  }
}

/** The chat itself names what the one who asks is at it. */
function giveChats(access: Access = "owner") {
  set("/api/chats", aChatPage([aChat("c1")]));
  const run = aRunOf("c1", 1, { ...OF_CHAT, state: "finished", answer: "Hi." });
  set("/api/chats/c1", {
    id: "c1",
    title: "Fees",
    opened_at: AT,
    opened_by_user: ADA,
    access,
    runs: [run],
  });
  set("/api/runs/c1-1", aRun("c1-1", OF_CHAT));
}

/** The project, as the server gives it to one with that access. */
function giveProject(access: Access) {
  const project = aProject("parking", {
    access,
    shared: true,
    owner: ADA,
    repository: "parking",
    remote: "https://example.org/parking.git",
    git_server: "forgejo",
    has_credential: true,
    instructions: "Use euros.",
    links: [{ name: "Tariffs", address: "https://example.org/tariffs", inside: false }],
  });
  set("/api/projects", [project]);
  set("/api/projects/parking", project);
}

beforeEach(() => {
  server = new FakeServer();
  set("/api/projects/parking/repository-pack", null);
  for (const run of ["one", "cars-1", "c1-1"]) set(`/api/runs/${run}/points`, []);
  set("/api/skills", aSkillList([aSkill("letter")]));
  set("/api/settings", someSettings());
  set("/api/users/active", { users: [ADA, BO, CY] });
  const member = { user: BO, access: "read", shared_at: AT };
  set("/api/projects/parking/members", { members: [member] });
  giveThreads();
  giveHeld();
  giveMemory();
  giveFiles();
  giveChats();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

/** Let the agents of each run that the page follows ask, wait and pause. */
async function feed() {
  const time = { time: AT, by_user: ADA };
  const agents = [
    anAgent("a", null, { state: "waiting", question: "Which rate?", commands: [COMMAND] }),
    anAgent("b", "a", { messages: [{ id: "m", text: "Stop.", ...time }] }),
    aPausedAgent("c", "a"),
  ];
  for (const socket of FakeSocket.all.filter((one) => one.url.includes("/api/live/runs/"))) {
    act(() => {
      socket.onopen?.();
      for (const agent of agents) socket.send({ kind: "agent_changed", agent });
    });
  }
  await settle();
}

function nameOf(element: Element): string {
  const { labels } = element as HTMLInputElement;
  const label = element.getAttribute("aria-label") ?? labels?.[0]?.textContent;
  return label ?? element.textContent;
}

interface Seen {
  controls: string[];
  text: string;
}

/** Open a page as one of the three, press what is to press, and say what stands there. */
async function see(address: string, access: Access, press: string[]): Promise<Seen> {
  giveChats(access);
  window.location.hash = address;
  giveProject(access);
  // The two pages over all projects show what they are given and ask nobody. So all three
  // are given the same there.
  const overAll = address === "#/overview" || address === "#/waiting";
  giveWaiting(overAll ? "owner" : access);
  const user = { ...(access === "owner" ? ADA : BO), role: "user" } as const;
  render(
    <UserContext value={user}>
      <App />
    </UserContext>,
  );
  await join();
  await feed();
  const main = document.querySelector("main");
  if (main === null) throw new Error("There is no page.");
  for (const words of press) {
    const found = [...main.querySelectorAll("button, summary")].find((one) =>
      one.textContent.includes(words),
    );
    if (found === undefined) throw new Error(`Nothing to press says ${words}.`);
    fireEvent.click(found);
    await settle();
  }
  const all = main.querySelectorAll("button, input, textarea, select");
  const controls = [...new Set([...all].map(nameOf))].sort();
  const text = main.textContent;
  cleanup();
  return { controls, text };
}

function without(all: string[], some: string[]): string[] {
  return all.filter((one) => !some.includes(one));
}

interface Page {
  address: string;
  /** What to press first, by its words. */
  press?: string[];
  /** What a reader can use. */
  stays: string[];
  /** What a writer can use besides, and the owner besides that. */
  writer?: string[];
  owner?: string[];
  /** A reader sees in place of a text field who owns this. */
  insteadOfField?: "project" | "chat";
}

const FILTERS_OF_THREADS = [
  "A person 1",
  "All 1",
  "Anyone 1",
  "Closed 0",
  "Find a thread",
  "Open 1",
  "The coordinator 0",
  "Waiting for you 0",
  "Working 0",
];
const OF_MEMORY = [
  "Blocked 0",
  "Find in the memory",
  "In use 1",
  "Kind",
  "Left out 0",
  "Offered 1",
  "Out of date 0",
];
const ON_ANSWERS = ["Add files", "Answer", "Files to add", "Send the answer"];
const AGENTS = ["asks 1 reader", "paused 3 reader", "works 2 reader"];
const OF_RUN = ["Compact the history of 1 reader now", "Stop the run"];
const VERDICT = ["Allow", "Refuse"];
const DECIDE = ["Decide", "Leave it out", "Take it in"];
const REMOVED = ["Bring old.csv back", "Remove old.csv for good"];
const FIND_FILES = ["Find a removed file", "Kind", "Order"];
const OF_ENTRY = ["Add to the instructions", "Block", "Change", "Pin it"];
const ON_MEMORY = ["Decide", "Make room", "Write an entry"];

const PAGES: Page[] = [
  {
    address: "#/projects/parking",
    stays: [],
    writer: [
      ...ON_ANSWERS,
      "Close without the result",
      "Compact the talk with the coordinator now",
      "Leave it on its branch",
      "Let it go on",
      "Let the line go on",
      "Send",
      "Take the result",
      "To the coordinator",
      "Try again",
    ],
    owner: [...VERDICT, ...DECIDE],
    insteadOfField: "project",
  },
  {
    address: "#/projects/parking/threads",
    stays: FILTERS_OF_THREADS,
    writer: ["New thread"],
  },
  {
    address: "#/threads/cars",
    stays: [],
    writer: [
      ...ON_ANSWERS,
      "Add the task",
      "Close the thread",
      "Message to 1 reader",
      "Send",
      "The next task",
    ],
    owner: VERDICT,
    insteadOfField: "project",
  },
  {
    address: "#/threads/held",
    stays: ["Copy the name of the branch"],
    writer: [
      "Add files",
      "Add it and let the line go on",
      "Add it to wait",
      "Try again",
      "Close the thread",
      "Files to add",
      "Let the line go on",
      "Take out run 3",
      "The next task",
      "Use it as the next task",
    ],
    insteadOfField: "project",
  },
  { address: "#/threads/done", stays: [], writer: ["Open it again"] },
  {
    address: "#/runs/one",
    stays: AGENTS,
    writer: [...ON_ANSWERS, ...OF_RUN, "Message to 1 reader", "Send"],
    owner: VERDICT,
    insteadOfField: "project",
  },
  {
    address: "#/runs/one",
    press: ["paused 3 reader"],
    stays: AGENTS,
    writer: [
      ...ON_ANSWERS,
      "Compact the history of 3 reader now",
      "Let 3 reader go on now",
      "Message to 3 reader",
      "Send",
      "Stop the run",
    ],
    owner: VERDICT,
    insteadOfField: "project",
  },
  {
    address: "#/runs/c1-1",
    stays: AGENTS,
    writer: [...ON_ANSWERS, ...OF_RUN],
    owner: VERDICT,
    insteadOfField: "chat",
  },
  {
    address: "#/chats/c1",
    stays: [],
    writer: ["Add files", "Files to add", "Send", "Your message"],
    owner: ["Continue in a project", "Rename", "Share"],
    insteadOfField: "chat",
  },
  { address: "#/projects/parking/instructions", stays: [], owner: ["Edit"] },
  {
    address: "#/projects/parking/memory",
    stays: OF_MEMORY,
    owner: [...ON_MEMORY, "Change the limits", "Write a note"],
  },
  {
    address: "#/projects/parking/memory",
    press: ["Prices."],
    stays: OF_MEMORY,
    owner: [...ON_MEMORY, "Change the limits", "Write a note", ...OF_ENTRY],
  },
  {
    address: "#/projects/parking/memory",
    press: ["Offered 1"],
    stays: OF_MEMORY,
    owner: [...ON_MEMORY, "Leave it out", "Take it in"],
  },
  { address: "#/projects/parking/memory/5", stays: [], owner: OF_ENTRY },
  { address: "#/projects/parking/memory/7", stays: [], owner: DECIDE },
  { address: "#/projects/parking/memory/8", stays: [], owner: ["Change", "Remove"] },
  {
    address: "#/projects/parking/attachments",
    stays: [...FIND_FILES, "Find a file", "Preview plan.csv"],
    owner: [...REMOVED, "Add a file", "New version of plan.csv", "Remove plan.csv"],
  },
  {
    address: "#/projects/parking/attachments/links",
    stays: ["Find a link"],
    owner: ["Add a link", "Change the link Tariffs", "Remove the link Tariffs"],
  },
  { address: "#/projects/parking/skills", stays: [], owner: ["Change"] },
  {
    address: "#/projects/parking/results",
    stays: [...FIND_FILES, "Find a result", "Preview report.md"],
    owner: [...REMOVED, "New version of report.md", "Remove report.md"],
  },
  {
    address: "#/projects/parking/results/repository",
    stays: ["Pack the repository", "State to pack"],
  },
  {
    address: "#/projects/parking/settings",
    stays: ["Pack the repository"],
    owner: [
      "Access",
      "Archive the project",
      "Change",
      "Change the access of Bo",
      "End the access of Bo",
      "Hand over",
      "Remove it",
      "Replace the credential",
      "Share",
      "User",
    ],
  },
];

test.each(PAGES)("$address $press", async (page) => {
  const { address, press = [], stays, writer = [], owner = [] } = page;
  const read = await see(address, "read", press);
  const write = await see(address, "write", press);
  const own = await see(address, "owner", press);
  for (const { text } of [read, write, own]) {
    expect(text).not.toMatch(/not be loaded|cannot be loaded/);
  }
  expect(read.controls).toEqual([...stays].sort());
  expect(without(write.controls, read.controls)).toEqual([...writer].sort());
  expect(without(own.controls, write.controls)).toEqual([...owner].sort());
  const instead = /You can read this (project|chat)\. Ada owns it\./.exec(read.text);
  expect(instead?.[1]).toBe(page.insteadOfField);
  expect(write.text + own.text).not.toContain("You can read this");
});

test.each(["#/runs/one", "#/threads/cars"])(
  "%s shows a waiting command to everybody, and says who decides to all but the owner",
  async (address) => {
    const asked = /May the agent [^?]+ run this command\?/g;
    const words = "Only Ada decides on this command.";
    for (const access of ["read", "write"] as const) {
      const { text } = await see(address, access, []);
      expect(text.match(asked)).toHaveLength(1);
      expect(text).toContain(words);
    }
    const own = await see(address, "owner", []);
    expect(own.text.match(asked)).toHaveLength(1);
    expect(own.text).not.toContain(words);
  },
);

test.each(["#/runs/one", "#/threads/cars"])(
  "%s shows a question to one who reads, who is not asked",
  async (address) => {
    const { text } = await see(address, "read", []);
    expect(text).toMatch(/The agent( \d+ \w+)? asksWhich rate\?/);
    expect(text).not.toContain("asks you");
  },
);

// The server gives these pages only what the one who asks may act on, and a new chat is
// open to every user. So all three can use the same.
test.each(["#/overview", "#/waiting", "#/chats", "#/chats/new"])(
  "%s is the same for all",
  async (address) => {
    const own = await see(address, "owner", []);
    for (const access of ["write", "read"] as const) {
      expect((await see(address, access, [])).controls).toEqual(own.controls);
    }
    expect(own.controls).not.toEqual([]);
  },
);
