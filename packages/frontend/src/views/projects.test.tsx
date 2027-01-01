import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { ProjectDefaults } from "../api/types";
import type { Run } from "../api/types";
import { App } from "../App";
import {
  FakeServer,
  aProject,
  aRun,
  aThread,
  aThreadInPage,
  aThreadPage,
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

async function open(address: string) {
  window.location.hash = address;
  render(<App />);
  await join();
}

function page() {
  return within(screen.getByRole("main"));
}

function fill(label: string, value: string) {
  fireEvent.change(page().getByLabelText(label), { target: { value } });
}

async function press(name: string | RegExp) {
  fireEvent.click(page().getByRole("button", { name }));
  await settle();
}

test("a project is entered and its page opens", async () => {
  await open("#/projects");
  expect(page().getByText("There is no project yet.")).toBeTruthy();
  await press("New project");
  fill("Name", "parking");
  fill("Description", "Lots.");
  fill("Instructions", "Write English.\nTest first.");
  expect(page().getByLabelText<HTMLTextAreaElement>("Instructions").maxLength).toBe(4000);
  server.answers.set("/api/projects", { status: 201, body: aProject("parking") });
  const lasting = page().getByLabelText<HTMLInputElement>(/lasting name/);
  // Without a repository there is no branch.
  expect(lasting.disabled).toBe(true);
  fill("Repository", "Parking");
  expect(lasting.disabled).toBe(false);
  fireEvent.click(lasting);
  fill("Threads start at the branch", "team/next");
  fill("Address of the remote", " https://git.example.org/one/parking.git ");
  await press("Enter the project");
  expect(server.sent).toEqual([
    {
      method: "POST",
      path: "/api/projects",
      body: {
        name: "parking",
        description: "Lots.",
        instructions: "Write English.\nTest first.",
        repository: "Parking",
        lasting_branches: true,
        start_branch: "team/next",
        remote: "https://git.example.org/one/parking.git",
      },
    },
  ]);
  expect(window.location.hash).toBe("#/projects/parking");
});

test("the form says in words what the server would refuse of a repository", async () => {
  await open("#/overview/new");
  fill("Name", "parking");
  const enter = () => page().getByRole<HTMLButtonElement>("button", { name: "Enter the project" });
  fill("Repository", "a folder");
  expect(page().getByRole("alert").textContent).toMatch(/^"a folder" is no name of a repository\./);
  expect(enter().disabled).toBe(true);
  fill("Repository", "Parking");
  expect(page().queryByRole("alert")).toBeNull();
  fill("Threads start at the branch", "a branch");
  expect(page().getByRole("alert").textContent).toMatch(/^"a branch" is no name of a branch\./);
  fill("Threads start at the branch", " main ");
  fill("Address of the remote", "git@example.org:one/parking.git");
  expect(page().getByRole("alert").textContent).toBe(
    "The address of a remote begins with http:// or https://.",
  );
  expect(enter().disabled).toBe(true);
  // What is not sent is not held against the form.
  fireEvent.click(page().getByLabelText("The system makes the repository"));
  expect(page().queryByRole("alert")).toBeNull();
  expect(enter().disabled).toBe(false);
  fireEvent.click(page().getByLabelText("The system makes the repository"));
  fill("Address of the remote", "https://git.example.org/one/parking.git");
  server.answers.set("/api/projects", { status: 201, body: aProject("parking") });
  await press("Enter the project");
  expect(server.sent[0]?.body).toMatchObject({ repository: "Parking", start_branch: "main" });
});

test("a project can ask for a repository that the system makes", async () => {
  await open("#/overview/new");
  fill("Name", "parking");
  fill("Repository", "Parking");
  fireEvent.click(page().getByLabelText("The system makes the repository"));
  // The server refuses a name, a branch and a remote beside it.
  for (const label of ["Repository", "Threads start at the branch", "Address of the remote"]) {
    expect(page().queryByLabelText(label)).toBeNull();
  }
  const lasting = page().getByLabelText<HTMLInputElement>(/lasting name/);
  expect(lasting.disabled).toBe(false);
  fireEvent.click(lasting);
  server.answers.set("/api/projects", { status: 201, body: aProject("parking") });
  await press("Enter the project");
  expect(server.sent.map((one) => one.body)).toEqual([
    {
      name: "parking",
      description: "",
      instructions: "",
      makes_repository: true,
      lasting_branches: true,
    },
  ]);
});

test("the reason of the server is shown when a project is refused", async () => {
  await open("#/projects");
  await press("New project");
  fill("Name", "parking");
  const detail = "Another project has this name.";
  server.answers.set("/api/projects", { status: 409, body: { detail } });
  await press("Enter the project");
  expect(page().getByRole("alert").textContent).toBe(detail);
  server.answers.set("/api/projects", { status: 422, body: { detail: [] } });
  await press("Enter the project");
  expect(page().getByRole("alert").textContent).toContain("one of the fields");
  expect(page().getByLabelText<HTMLInputElement>("Name").value).toBe("parking");
});

const THREADS = "/api/projects/parking/threads/page";

function giveProject(changes = {}) {
  server.gives.set("/api/projects/parking", aProject("parking", changes));
  server.gives.set(`${THREADS}?state=open`, aThreadPage([]));
}

/** The rows of the list, each as its title, what stands below it and its state. */
function rows() {
  return page()
    .queryAllByRole("listitem")
    .map((row) => [
      row.querySelector(".what")?.firstChild?.textContent,
      row.querySelector(".about")?.textContent,
      row.querySelector(".chip")?.textContent,
    ]);
}

test("each thread shows how it stands, with its runs and who opened it", async () => {
  giveProject();
  const last = {
    id: "r",
    place: 2,
    state: "running",
    opened_at: "2026-01-05T03:04:05Z",
  } as const;
  const threads = [
    aThreadInPage("works", { standing: "working", runs: 3, in_line: 1, last_run: last }),
    aThreadInPage("held", { standing: "held", runs: 1 }),
    aThreadInPage("asks", { standing: "asks", runs: 1 }),
    aThreadInPage("spent", { standing: "asks", runs: 1, pauses_waiting: 1 }),
    aThreadInPage("done", { standing: "finished", runs: 1, opened_by: "coordinator" }),
    aThreadInPage("new"),
    aThreadInPage("failed", { standing: "failed", runs: 1 }),
    aThreadInPage("stopped", { standing: "stopped", runs: 2 }),
  ] as const;
  const counts = {
    by_state: { every: 8, open: 7, closed: 1, working: 2, waiting: 1, outside: 0 },
    by_opener: { every: 7, person: 6, coordinator: 1 },
  };
  server.gives.set(`${THREADS}?state=open`, aThreadPage([...threads], counts));
  await open("#/projects/parking/threads");
  expect(rows()).toEqual([
    ["thread works", "3 runs, 1 in line. Opened by a person.", "running"],
    ["thread held", "1 run. Opened by a person.", "held"],
    ["thread asks", "1 run. Opened by a person.", "asks"],
    ["thread spent", "1 run. Opened by a person.", "paused"],
    ["thread done", "1 run. Opened by the coordinator.", "up to date"],
    ["thread new", "No run yet. Opened by a person.", "new"],
    ["thread failed", "1 run. Opened by a person.", "failed"],
    ["thread stopped", "2 runs. Opened by a person.", "stopped"],
  ]);
  const [works, held] = page().getAllByRole("listitem");
  expect(works?.querySelector("a")?.getAttribute("href")).toBe("#/threads/works");
  // The time is that of the newest run, or that of the thread without one.
  expect(works?.querySelector("time")?.dateTime).toBe("2026-01-05T03:04:05Z");
  expect(held?.querySelector("time")?.dateTime).toBe("2026-01-02T03:04:05Z");
  const pills = (name: string) =>
    within(page().getByRole("group", { name }))
      .getAllByRole("button")
      .map((pill) => pill.textContent);
  // The numbers are those of the server.
  expect(pills("State")).toEqual([
    "All 8",
    "Open 7",
    "Working 2",
    "Waiting for you 1",
    "Closed 1",
  ]);
  expect(pills("Opened by")).toEqual([
    "Opened byAnyone 7",
    "A person 6",
    "The coordinator 1",
  ].map((words) => words.replace("Opened by", "")));

  // The page stays current.
  const [first] = threads;
  server.gives.set(
    `${THREADS}?state=open`,
    aThreadPage([{ ...first, standing: "finished", runs: 1, in_line: 0 }], counts),
  );
  await tell({ what: "run", run_id: "works-2", project_id: "parking" });
  expect(rows()).toEqual([["thread works", "1 run. Opened by a person.", "up to date"]]);
});

test("the server narrows the threads by state, opener and title", async () => {
  giveProject();
  const one = (id: string) => aThreadPage([aThreadInPage(id)]);
  server.gives.set(`${THREADS}?state=open`, one("open"));
  server.gives.set(THREADS, aThreadPage([aThreadInPage("open"), aThreadInPage("shut")]));
  server.gives.set(`${THREADS}?state=closed`, one("closed"));
  server.gives.set(`${THREADS}?state=waiting`, one("waiting"));
  server.gives.set(`${THREADS}?state=working&opened_by=coordinator`, one("both"));
  server.gives.set(`${THREADS}?state=working&opened_by=coordinator&title=week+end`, {
    ...aThreadPage([]),
    by_state: { every: 3, open: 2, closed: 1, working: 0, waiting: 0, outside: 0 },
  });
  await open("#/projects/parking/threads");
  const titles = () => rows().map(([title]) => title);
  // The open threads are shown first.
  const picked = () =>
    within(page().getByRole("group", { name: "State" }))
      .getAllByRole("button")
      .filter((pill) => pill.getAttribute("aria-pressed") === "true")
      .map((pill) => pill.textContent);
  expect(titles()).toEqual(["thread open"]);
  expect(picked()).toEqual(["Open 1"]);
  // All of them are asked for without a state.
  await press(/^All/);
  expect(titles()).toEqual(["thread open", "thread shut"]);
  expect(picked()).toEqual(["All 2"]);
  expect(server.asked).toContain(`${THREADS}?most=20`);
  await press(/^Closed/);
  expect(titles()).toEqual(["thread closed"]);
  await press(/^Waiting for you/);
  expect(titles()).toEqual(["thread waiting"]);
  await press(/^Working/);
  await press(/^The coordinator/);
  expect(titles()).toEqual(["thread both"]);
  fill("Find a thread", " week end ");
  await settle();
  expect(titles()).toEqual([]);
  expect(page().getByText("No thread fits.")).toBeTruthy();
  expect(server.asked.filter((path) => path.startsWith(THREADS)).at(-1)).toBe(
    `${THREADS}?state=working&opened_by=coordinator&title=week+end&most=20`,
  );
});

test("the threads whose results stayed out have a pick of their own", async () => {
  giveProject();
  const counts = (outside: number) => ({
    by_state: { every: 9, open: 2, closed: 7, working: 0, waiting: 0, outside },
  });
  const states = () =>
    within(page().getByRole("group", { name: "State" }))
      .getAllByRole("button")
      .map((pill) => pill.textContent);
  server.gives.set(`${THREADS}?state=open`, aThreadPage([aThreadInPage("open")], counts(0)));
  await open("#/projects/parking/threads");
  // Without such a thread the pick is left out.
  expect(states()).toEqual(["All 9", "Open 2", "Working 0", "Waiting for you 0", "Closed 7"]);

  server.gives.set(`${THREADS}?state=open`, aThreadPage([aThreadInPage("open")], counts(3)));
  server.gives.set(`${THREADS}?state=outside`, aThreadPage([aThreadInPage("by")], counts(3)));
  await tell({ what: "thread", thread_id: "by", project_id: "parking" });
  expect(states().at(-1)).toBe("Not brought in 3");
  await press(/^Not brought in/);
  expect(rows().map(([title]) => title)).toEqual(["thread by"]);

  // The pick stays while it is picked, also when the last one came in.
  server.gives.set(`${THREADS}?state=outside`, aThreadPage([], counts(0)));
  await tell({ what: "thread", thread_id: "by", project_id: "parking" });
  expect(states().at(-1)).toBe("Not brought in 0");
  expect(page().getByText("No thread fits.")).toBeTruthy();
});

test("an address leads to the threads whose results stayed out", async () => {
  giveProject();
  server.gives.set(`${THREADS}?state=outside`, aThreadPage([aThreadInPage("by")]));
  await open("#/projects/parking/outside");
  expect(rows().map(([title]) => title)).toEqual(["thread by"]);
  const picked = page().getByRole("button", { name: /^Not brought in/ });
  expect(picked.getAttribute("aria-pressed")).toBe("true");
  // It is the page of the threads for the tabs as well.
  const tab = page().getByRole("link", { name: "Threads" });
  expect(tab.getAttribute("aria-current")).toBe("page");
});

test("a closed thread says in its row what became of its result", async () => {
  server.gives.set(
    "/api/projects/parking",
    aProject("parking", { repository: "Parking", moves_start: true }),
  );
  const result = (state: "brought_in" | "beside" | "not_asked") => ({
    state,
    taken: state !== "not_asked",
    commit: null,
    start_branch: "main",
  });
  const closed = {
    state: "closed",
    standing: "closed",
    runs: 1,
    work_branch: "officina/first/agent",
  } as const;
  const again = { ...closed, state: "open", result: result("beside") } as const;
  // Somebody opened it again after its result was taken.
  const before = { taken_before: { ...result("brought_in"), counts_to: 1 } };
  server.gives.set(
    `${THREADS}?state=open`,
    aThreadPage([
      aThreadInPage("in", { ...closed, runs: 2, result: result("brought_in") }),
      aThreadInPage("by", { ...closed, result: result("beside") }),
      aThreadInPage("no", { ...closed, result: result("not_asked") }),
      aThreadInPage("old", { ...closed, result: null }),
      aThreadInPage("none", { ...closed, work_branch: null, result: null }),
      aThreadInPage("again", { ...again, standing: "finished" }),
      aThreadInPage("works", { ...again, standing: "working" }),
      aThreadInPage("open", { ...closed, state: "open", standing: "finished" }),
      aThreadInPage("on", { ...closed, ...before, state: "open", standing: "finished" }),
      aThreadInPage("rest", { ...closed, ...before, runs: 2, result: result("not_asked") }),
    ]),
  );
  await open("#/projects/parking/threads");
  expect(rows().map(([, about, state]) => [about, state])).toEqual([
    ["2 runs. Opened by a person. Result: brought in.", "closed"],
    ["1 run. Opened by a person. Result: not brought in.", "closed"],
    ["1 run. Opened by a person. Result: not taken.", "closed"],
    // It was closed before the server kept results.
    ["1 run. Opened by a person. Result: not known.", "closed"],
    ["1 run. Opened by a person.", "closed"],
    // Its result stayed out. A run that works comes first.
    ["1 run. Opened by a person. Result: not brought in.", "open again"],
    ["1 run. Opened by a person. Result: not brought in.", "running"],
    ["1 run. Opened by a person.", "up to date"],
    ["1 run. Opened by a person. Result: taken up to run 1.", "up to date"],
    ["2 runs. Opened by a person. Result: not taken after run 1.", "closed"],
  ]);
});

test("a long list of threads comes in parts, and what stands there stays", async () => {
  giveProject();
  const some = (from: number, to: number) =>
    Array.from({ length: from - to + 1 }, (_, at) => aThreadInPage(`t${String(from - at)}`));
  server.gives.set(`${THREADS}?state=open`, aThreadPage(some(57, 1)));
  await open("#/projects/parking/threads");
  const titles = () => rows().map(([title]) => title);
  /** The line below the list with its button. */
  const line = () =>
    page().queryByRole("button", { name: "Show more" })?.parentElement?.textContent;
  expect(titles()).toEqual(some(57, 38).map(({ title }) => title));
  expect(line()).toBe("20 of 57Show more");
  await press("Show more");
  expect(rows()).toHaveLength(40);
  expect(line()).toBe("40 of 57Show more");
  // A new thread takes no row away, neither the last one nor those that came later.
  server.gives.set(`${THREADS}?state=open`, aThreadPage(some(58, 1)));
  await tell({ what: "thread", project_id: "parking", thread_id: "t58" });
  expect(titles()).toEqual(some(58, 18).map(({ title }) => title));
  expect(line()).toBe("41 of 58Show more");
  await press("Show more");
  expect(rows()).toHaveLength(58);
  expect(line()).toBeUndefined();
  // Another filter begins anew.
  server.gives.set(THREADS, aThreadPage(some(90, 1)));
  await press(/^All/);
  expect(line()).toBe("20 of 90Show more");
  await press(/^Open/);
  expect(line()).toBe("20 of 58Show more");
});

test("the open threads are counted at the tab and at the entry of the bar", async () => {
  giveProject();
  server.gives.set("/api/projects", [aProject("parking")]);
  server.gives.set(`${THREADS}?most=1`, {
    ...aThreadPage([aThreadInPage("a")], { older: true }),
    by_state: { every: 5, open: 4, closed: 1, working: 1, waiting: 0, outside: 0 },
  });
  await open("#/projects/parking/threads");
  const tab = page().getByRole("link", { name: "Threads 4" });
  expect(tab.getAttribute("aria-current")).toBe("page");
  const bar = within(screen.getByRole("navigation", { name: "Pages" }));
  expect(bar.getByRole("link", { name: "Threads 4" })).toBeTruthy();
});

test("a thread is opened and its page opens", async () => {
  giveProject();
  await open("#/projects/parking/threads");
  expect(page().getByText(/There is no thread yet/)).toBeTruthy();
  await press("New thread");
  fill("Title of the thread", "Count cars");
  const path = "/api/projects/parking/threads";
  server.answers.set(path, { status: 201, body: aThread("count-cars") });
  await press("Open the thread");
  expect(server.sent).toEqual([
    { method: "POST", path, body: { title: "Count cars" } },
  ]);
  expect(window.location.hash).toBe("#/threads/count-cars");
});

test("a new project can move its start with each result that is taken", async () => {
  await open("#/overview/new");
  fill("Name", "parking");
  const moves = page().getByLabelText<HTMLInputElement>(/moves the branch that threads start/);
  // Without a repository there is no start.
  expect(moves.disabled).toBe(true);
  fill("Repository", "Parking");
  expect(moves.disabled).toBe(false);
  expect(page().getByText(/only while that branch is checked out nowhere/)).toBeTruthy();
  fireEvent.click(moves);
  server.answers.set("/api/projects", { status: 201, body: aProject("parking") });
  await press("Enter the project");
  expect(server.sent[0]?.body).toEqual({
    name: "parking",
    description: "",
    instructions: "",
    repository: "Parking",
    lasting_branches: false,
    moves_start: true,
  });
});

test("a repository that the system makes needs no switch for its start", async () => {
  await open("#/overview/new");
  fill("Name", "parking");
  fireEvent.click(page().getByLabelText("The system makes the repository"));
  expect(page().queryByLabelText(/moves the branch that threads start/)).toBeNull();
  expect(
    page().getByText(/moves the start of new threads in a repository that the system makes/),
  ).toBeTruthy();
  server.answers.set("/api/projects", { status: 201, body: aProject("parking") });
  await press("Enter the project");
  expect(server.sent[0]?.body).not.toHaveProperty("moves_start");
});

test("a new project can keep its files on a disk of the workers", async () => {
  await open("#/overview/new");
  fill("Name", "parking");
  const place = page().getByLabelText<HTMLSelectElement>("The files of the project lie");
  expect(place.value).toBe("server");
  expect(page().getByText(/can change while the project has no files/)).toBeTruthy();
  fill("The files of the project lie", "disk");
  server.answers.set("/api/projects", { status: 201, body: aProject("parking") });
  await press("Enter the project");
  expect(server.sent).toEqual([
    {
      method: "POST",
      path: "/api/projects",
      body: {
        name: "parking",
        description: "",
        instructions: "",
        lasting_branches: false,
        files_at: "disk",
      },
    },
  ]);
});

test("the form for a thread can be put away, and an archived project has none", async () => {
  giveProject();
  await open("#/projects/parking/threads");
  await press("New thread");
  await press("Cancel");
  expect(page().queryByLabelText("Title of the thread")).toBeNull();
  cleanup();
  giveProject({ archived_at: "2026-01-03T03:04:05Z" });
  await open("#/projects/parking/threads");
  expect(page().getByText("archived").className).toBe("chip idle");
  expect(page().queryByRole("button", { name: "New thread" })).toBeNull();
});

test("a server that knows no remote yet breaks no page of a run", async () => {
  const run: Partial<Run> = aRun("one");
  delete run.remote_branch;
  delete run.remote_commit;
  server.gives.set("/api/runs/one", run);
  await open("#/runs/one");
  expect(page().getByText("task one")).toBeTruthy();
  expect(page().queryByText(/when the run began/)).toBeNull();
});

test("the page of a run says what the remote had", async () => {
  const commit = "0123456789".repeat(4);
  const changes = { remote_branch: "main", remote_commit: commit };
  server.gives.set("/api/runs/one", aRun("one", changes));
  await open("#/runs/one");
  const said = page().getByText(/when the run began/);
  expect(said.textContent).toBe("The remote had main at 0123456 when the run began");
});

test("a project that the server does not know is said", async () => {
  await open("#/projects/other/threads");
  expect(page().getByRole("alert").textContent).toContain("no project with this id");
  cleanup();
  await open("#/projects/other/settings");
  expect(page().getByRole("alert").textContent).toContain("no project with this id");
});

const BEGIN: ProjectDefaults = {
  results: "manual",
  questions: "auto",
  memory: "auto",
  pinned_size: 3000,
  thread_points_size: 1000,
  directory_size: 1500,
  archive_size: 5_000_000,
  skills: "all",
  coordinator_model: "sonnet",
  notices: false,
  threads_at_work: 2,
  lasting_branches: true,
};

test("a new project begins with the values of the settings for all projects", async () => {
  server.gives.set("/api/settings", {
    writing_rules: "",
    answer_language: "",
    new_project: BEGIN,
  });
  await open("#/projects");
  await press("New project");
  fill("Name", "parking");
  const values = page().getByText("What it begins with, from the settings for all projects");
  expect(values.closest("details")?.open).toBe(false);
  expect(page().getByLabelText<HTMLInputElement>("Model of the coordinator").value).toBe("sonnet");
  // The branches of threads have one field, and it begins with the value too.
  expect(page().getAllByLabelText(/lasting name/)).toHaveLength(1);
  fill("Repository", "Parking");
  expect(page().getByLabelText<HTMLInputElement>(/lasting name/).checked).toBe(true);
  fill("Threads that work side by side", "4");
  server.answers.set("/api/projects", { status: 201, body: aProject("parking") });
  await press("Enter the project");
  expect(server.sent[0]?.body).toEqual({
    name: "parking",
    description: "",
    instructions: "",
    repository: "Parking",
    lasting_branches: true,
    results: "manual",
    questions: "auto",
    memory: "auto",
    pinned_size: 3000,
    thread_points_size: 1000,
    directory_size: 1500,
    archive_size: 5_000_000,
    coordinator_model: "sonnet",
    notices: false,
    threads_at_work: 4,
  });
});
