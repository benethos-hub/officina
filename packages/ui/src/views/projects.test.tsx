import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Run } from "../api/types";
import { App } from "../App";
import {
  FakeServer,
  aProject,
  aQuestion,
  aRun,
  aRunOf,
  aThread,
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

test("a tile shows what works in a project and what waits for a person", async () => {
  server.gives.set("/api/projects", [
    aProject("parking", { description: "Lots.", repository: "Parking" }),
    aProject("trains"),
  ]);
  server.gives.set("/api/runs?at_work=true", [aRunOf("a", 1), aRunOf("b", 1)]);
  server.gives.set("/api/waiting", [aQuestion("a-1", { project_id: "parking" })]);
  await open("");
  const projects = within(page().getByRole("region", { name: "Projects" }));
  const [parking, trains] = projects.getAllByRole("link");
  expect(parking?.getAttribute("href")).toBe("#/projects/parking");
  expect(parking?.textContent).toBe("parkingneeds youLots.1 waits for you, 2 work");
  expect(trains?.textContent).toBe("trainsat restWithout a repository");
});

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

function giveProject(changes = {}) {
  server.gives.set("/api/projects/parking", aProject("parking", changes));
  server.gives.set("/api/projects/parking/threads", []);
  server.gives.set("/api/runs?project=parking", []);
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
  server.gives.set("/api/projects/parking/threads", [
    aThread("works", { branch: "agent-xt/parking/works" }),
    aThread("held", { held_by: "held-1" }),
    aThread("asks"),
    aThread("done", { opened_by: "coordinator" }),
    aThread("closed", { state: "closed" }),
    aThread("new"),
    aThread("failed"),
    aThread("talk", { kind: "console" }),
  ]);
  // The newest come first.
  server.gives.set("/api/runs?project=parking", [
    aRunOf("works", 3, { state: "waiting" }),
    aRunOf("works", 2, { state: "running" }),
    aRunOf("works", 1, { state: "finished", branch: "agent-xt/a/b" }),
    aRunOf("held", 1, { state: "failed" }),
    aRunOf("asks", 1, { state: "running" }),
    aRunOf("done", 1, { state: "finished", branch: "agent-xt/c/d" }),
    aRunOf("closed", 1, { state: "finished" }),
    aRunOf("failed", 1, { state: "failed" }),
  ]);
  server.gives.set("/api/waiting", [aQuestion("asks-1", { thread_id: "asks" })]);
  await open("#/projects/parking/threads");
  // The open ones are shown first. The console is no thread to work in.
  expect(rows()).toEqual([
    ["thread works", "3 runs, 1 in line. Opened by a person.", "running"],
    ["thread held", "1 run. Opened by a person.", "held"],
    ["thread asks", "1 run. Opened by a person.", "asks"],
    ["thread done", "1 run. Opened by the coordinator.", "up to date"],
    ["thread new", "No run yet. Opened by a person.", "new"],
    ["thread failed", "1 run. Opened by a person.", "failed"],
  ]);
  const [works] = page().getAllByRole("listitem");
  expect(works?.querySelector("a")?.getAttribute("href")).toBe("#/threads/works");
  const states = within(page().getByRole("group", { name: "State" }));
  expect(states.getAllByRole("button").map((pill) => pill.textContent)).toEqual([
    "Open 6",
    "Working 2",
    "Waiting for you 1",
    "Closed 1",
  ]);

  // The page stays current.
  server.gives.set("/api/runs?project=parking", [
    aRunOf("works", 1, { state: "finished" }),
  ]);
  await tell({ what: "run", run_id: "works-2", project_id: "parking" });
  expect(rows()[0]).toEqual(["thread works", "1 run. Opened by a person.", "up to date"]);
});

test("the threads are narrowed by their state, who opened them and their title", async () => {
  giveProject();
  server.gives.set("/api/projects/parking/threads", [
    aThread("rates", { title: "Weekend rates" }),
    aThread("report", { title: "Monthly report", opened_by: "coordinator" }),
    aThread("ticket", { title: "Day ticket", state: "closed" }),
  ]);
  server.gives.set("/api/runs?project=parking", [aRunOf("rates", 1)]);
  server.gives.set("/api/waiting", [aQuestion("rates-1", { thread_id: "rates" })]);
  await open("#/projects/parking/threads");
  const titles = () => rows().map(([title]) => title);
  expect(titles()).toEqual(["Weekend rates", "Monthly report"]);
  await press(/^Closed/);
  expect(titles()).toEqual(["Day ticket"]);
  await press(/^Waiting for you/);
  expect(titles()).toEqual(["Weekend rates"]);
  await press(/^Open/);
  await press("The coordinator");
  expect(titles()).toEqual(["Monthly report"]);
  await press("Anyone");
  fill("Find a thread", "week");
  expect(titles()).toEqual(["Weekend rates"]);
  fill("Find a thread", "nothing like it");
  expect(page().getByText("No thread fits.")).toBeTruthy();
});

test("the newest twenty threads are shown, and a row shows older ones", async () => {
  giveProject();
  const many = Array.from({ length: 25 }, (_, at) => aThread(`t${String(at)}`));
  server.gives.set("/api/projects/parking/threads", many);
  await open("#/projects/parking/threads");
  expect(page().getAllByRole("link", { name: /^thread t/ })).toHaveLength(20);
  await press("Show older threads");
  expect(page().getAllByRole("link", { name: /^thread t/ })).toHaveLength(25);
  expect(page().queryByRole("button", { name: "Show older threads" })).toBeNull();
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
