import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Project, Run } from "../api/types";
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

async function press(name: string) {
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

test("each thread shows how it stands, with its branch and its last run", async () => {
  giveProject();
  server.gives.set("/api/projects/parking/threads", [
    aThread("works", { branch: "agent-xt/parking/works" }),
    aThread("held", { held_by: "held-1" }),
    aThread("asks"),
    aThread("done"),
    aThread("closed", { state: "closed" }),
    aThread("new"),
    aThread("failed"),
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
  const rows = page()
    .getAllByRole("listitem")
    .map((row) => [
      row.querySelector(".title")?.textContent,
      row.querySelector(".chip")?.textContent,
      row.querySelector(".branch")?.textContent,
    ]);
  expect(rows).toEqual([
    ["thread works", "running", "agent-xt/parking/works"],
    ["thread held", "held", undefined],
    ["thread asks", "asks", undefined],
    ["thread done", "up to date", "agent-xt/c/d"],
    ["thread closed", "closed", undefined],
    ["thread new", "new", undefined],
    ["thread failed", "failed", undefined],
  ]);
  const [works] = page().getAllByRole("listitem");
  expect(works?.textContent).toContain("3 runs1 in line");
  expect(works?.querySelector("a")?.getAttribute("href")).toBe("#/threads/works");

  // The page stays current.
  server.gives.set("/api/runs?project=parking", [
    aRunOf("works", 1, { state: "finished" }),
  ]);
  await tell({ what: "run", run_id: "works-2", project_id: "parking" });
  expect(page().getAllByRole("listitem")[0]?.textContent).toContain("up to date");
});

test("a thread is opened and its page opens", async () => {
  giveProject();
  await open("#/projects/parking/threads");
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

test("the instructions of a project are changed", async () => {
  giveProject({ instructions: "Write English." });
  await open("#/projects/parking/threads");
  expect(page().getByText("Write English.")).toBeTruthy();
  await press("Edit");
  fill("Instructions", "Write German.");
  await press("Keep");
  expect(server.sent).toEqual([
    {
      method: "PATCH",
      path: "/api/projects/parking",
      body: { instructions: "Write German." },
    },
  ]);
  giveProject({ instructions: "Write German." });
  await tell({ what: "project", project_id: "parking" });
  expect(page().getByText("Write German.")).toBeTruthy();
});

test("a draft of the instructions can be dropped", async () => {
  giveProject();
  await open("#/projects/parking/threads");
  await press("Edit");
  fill("Instructions", "Write German.");
  await press("Cancel");
  expect(page().getByText("None yet.")).toBeTruthy();
  expect(server.sent).toEqual([]);
});

test("the settings of a project are shown and changed", async () => {
  giveProject({ repository: "Parking", papers: ["docs"], threads_at_work: 1 });
  await open("#/projects/parking/threads");
  const card = page().getByRole("region", { name: "Settings" });
  expect(card.textContent).toContain(
    "answered by the coordinator, a person when it is unsure",
  );
  expect(card.textContent).toContain("1 thread");
  fireEvent.click(within(card).getByRole("button", { name: "Change" }));
  fill("Who confirms the result of a thread", "manual");
  fill("Who answers the question of a thread", "ai");
  fill("Its model", " strong ");
  fill("Threads that work side by side", "4");
  fill("Papers that the coordinator reads", "docs\n\n README.md \n");
  fireEvent.click(page().getByLabelText(/hears when a thread/));
  await press("Keep the settings");
  expect(server.sent).toEqual([
    {
      method: "PATCH",
      path: "/api/projects/parking",
      body: {
        description: "",
        start_branch: null,
        lasting_branches: false,
        results: "manual",
        questions: "ai",
        coordinator: null,
        coordinator_model: "strong",
        notices: false,
        threads_at_work: 4,
        papers: ["docs", "README.md"],
      },
    },
  ]);
  expect(page().queryByLabelText("Its model")).toBeNull();
});

test("settings that the server refuses stay in the form", async () => {
  giveProject({ notices: false });
  await open("#/projects/parking/threads");
  expect(page().getByText("the coordinator hears of nothing")).toBeTruthy();
  await press("Change");
  // Without a repository there is nothing to read and no branch.
  expect(page().queryByLabelText("Papers that the coordinator reads")).toBeNull();
  fill("Type of the coordinator", "other");
  const detail = "There is no agent type other.";
  server.answers.set("/api/projects/parking", { status: 409, body: { detail } });
  await press("Keep the settings");
  expect(page().getByRole("alert").textContent).toBe(detail);
  expect(page().getByLabelText<HTMLInputElement>("Type of the coordinator").value).toBe(
    "other",
  );
});

test("the page says on which repository the project works", async () => {
  giveProject({ repository: "Parking", lasting_branches: true });
  await open("#/projects/parking/threads");
  expect(page().getByText("Parking")).toBeTruthy();
  expect(page().getByText("what is checked out")).toBeTruthy();
  expect(page().getByText("each thread has one with a lasting name")).toBeTruthy();
});

const REMOTE = "https://git.example.org/one/parking.git";

test("the remote of a project is entered and taken away", async () => {
  giveProject({ repository: "Parking" });
  await open("#/projects/parking/threads");
  expect(page().queryByText("Credential")).toBeNull();
  await press("Change");
  fill("Address of the remote", REMOTE);
  await press("Keep the settings");
  expect(server.sent[0]?.body).toMatchObject({ remote: REMOTE });

  giveProject({ repository: "Parking", remote: REMOTE });
  await tell({ what: "project", project_id: "parking" });
  expect(page().getByText(REMOTE)).toBeTruthy();
  expect(page().getByText("the branch that the remote names")).toBeTruthy();
  await press("Change");
  // An address that stays is not sent.
  await press("Keep the settings");
  expect(server.sent[1]?.body).not.toHaveProperty("remote");
  await press("Change");
  fill("Address of the remote", "");
  await press("Keep the settings");
  expect(server.sent[2]?.body).toMatchObject({ remote: null });
});

test("the credential for the remote is set and never shown", async () => {
  giveProject({ repository: "Parking", remote: REMOTE });
  await open("#/projects/parking/threads");
  const path = "/api/projects/parking/credential";
  expect(page().getByText("none")).toBeTruthy();
  await press("Enter a credential");
  const field = page().getByLabelText<HTMLInputElement>("Token or password");
  expect(field.type).toBe("password");
  const secret = "made up for this test";
  fill("Token or password", secret);
  const detail = "The server has no key to encrypt a credential with.";
  server.answers.set(path, { status: 409, body: { detail } });
  await press("Keep the credential");
  expect(page().getByRole("alert").textContent).toBe(detail);
  server.answers.delete(path);
  fill("Name of the user", "one");
  await press("Keep the credential");
  expect(server.sent).toEqual([
    { method: "PUT", path, body: { secret } },
    { method: "PUT", path, body: { secret, user: "one" } },
  ]);

  giveProject({ repository: "Parking", remote: REMOTE, has_credential: true });
  await tell({ what: "project", project_id: "parking" });
  expect(page().getByText("stored")).toBeTruthy();
  await press("Replace the credential");
  expect(page().getByLabelText<HTMLInputElement>("Token or password").value).toBe("");
  await press("Cancel");
  await press("Remove it");
  expect(server.sent[2]).toEqual({ method: "DELETE", path, body: undefined });
});

test("a server that knows no remote yet breaks no page", async () => {
  const project: Partial<Project> = aProject("parking", { repository: "Parking" });
  delete project.remote;
  delete project.has_credential;
  giveProject();
  server.gives.set("/api/projects/parking", project);
  await open("#/projects/parking/threads");
  expect(page().getByText("what is checked out")).toBeTruthy();
  expect(page().queryByText("Remote")).toBeNull();
  await press("Change");
  await press("Keep the settings");
  expect(server.sent[0]?.body).not.toHaveProperty("remote");
  cleanup();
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
});
