// The owner of a project, and the way to hand it over.

import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Project } from "../api/types";
import { App } from "../App";
import { FakeServer, aProject, aProjectInList, aProjectList, join, settle, tell } from "../live/fakeServer";
import { UserContext } from "../live/session";

const PATH = "/api/projects/parking";
const ROBIN = { id: "u1", name: "Robin" };
const KIM = { id: "u2", name: "Kim" };

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
  server.gives.set("/api/users/active", { users: [KIM, ROBIN] });
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

function giveProject(changes: Partial<Project>) {
  server.gives.set(PATH, aProject("parking", changes));
}

async function open(address = "#/projects/parking/settings") {
  window.location.hash = address;
  render(
    <UserContext value={{ ...ROBIN, role: "user" }}>
      <App />
    </UserContext>,
  );
  await join();
}

function card() {
  return within(screen.getByRole("region", { name: "Owner" }));
}

async function press(name: string) {
  fireEvent.click(card().getByRole("button", { name }));
  await settle();
}

function sharing() {
  return within(screen.getByRole("region", { name: "Who has access" }));
}

function giveMembers(...users: (typeof KIM)[]) {
  const members = users.map((user) => ({
    user,
    access: "read",
    shared_at: "2026-01-02T03:04:05Z",
  }));
  server.gives.set(`${PATH}/members`, { members });
}

test("the owner shares a project for reading", async () => {
  giveProject({ owner: ROBIN });
  giveMembers();
  await open();
  expect(sharing().getByText("You own this project.")).toBeTruthy();
  expect(sharing().getByText(/^They see all of the project/).textContent).toContain(
    "They can have its repository packed anew for that. They change nothing else in it.",
  );
  fireEvent.change(sharing().getByLabelText("User"), { target: { value: KIM.id } });
  giveMembers(KIM);
  fireEvent.click(sharing().getByRole("button", { name: "Share" }));
  await settle();
  expect(server.sent).toEqual([
    { method: "PUT", path: `${PATH}/members/u2`, body: { access: "read" } },
  ]);
  expect(sharing().getByRole("button", { name: "End the access of Kim" })).toBeTruthy();
});

test("the owner shares a project for writing and is told what that gives", async () => {
  giveProject({ owner: ROBIN });
  giveMembers();
  await open();
  fireEvent.change(sharing().getByLabelText("Access"), { target: { value: "write" } });
  const says = sharing().getByText(/^They read all of it and set the agents to work\./);
  expect(says.textContent).toContain("Files sent with their texts become attachments.");
  expect(says.textContent).toContain(
    "A command that a person has to allow waits for you.",
  );
  expect(says.textContent).toContain(
    "For their texts too, the coordinator confirms results and takes points into the" +
      " memory where your settings let it. It changes links, instructions and" +
      " attachments, and removes files, only when you ask.",
  );
  // The project has no remote, so there is nothing to push to.
  expect(says.textContent).not.toContain("Git server");
  fireEvent.change(sharing().getByLabelText("User"), { target: { value: KIM.id } });
  fireEvent.click(sharing().getByRole("button", { name: "Share" }));
  await settle();
  expect(server.sent).toEqual([
    { method: "PUT", path: `${PATH}/members/u2`, body: { access: "write" } },
  ]);
});

test("with a remote the owner is told that the agents of a writer can push", async () => {
  giveProject({ owner: ROBIN, remote: "https://git.example.org/cars.git" });
  giveMembers();
  await open();
  fireEvent.change(sharing().getByLabelText("Access"), { target: { value: "write" } });
  expect(sharing().getByText(/^They read all of it/).textContent).toContain(
    "Agents that they set to work can push to the Git server of the project, with its" +
      " credential where it has one. A plain push that their task asks for can run" +
      " without a question to you.",
  );
  // It has no credential, so there is none to get hold of.
  expect(sharing().getByText(/^They read all of it/).textContent).not.toContain(
    "get hold of",
  );
});

test("with a credential the owner is told that a writer can get hold of it", async () => {
  const remote = "https://git.example.org/cars.git";
  giveProject({ owner: ROBIN, remote, has_credential: true });
  giveMembers();
  await open();
  fireEvent.change(sharing().getByLabelText("Access"), { target: { value: "write" } });
  expect(sharing().getByText(/^They read all of it/).textContent).toContain(
    "Somebody who writes here can get hold of that credential, so use one that reaches" +
      " this repository alone.",
  );
});

test("who writes in a project of somebody else changes nothing on its settings", async () => {
  giveProject({ owner: KIM, access: "write" });
  giveMembers(ROBIN);
  await open();
  expect(card().getByText(/^Kim owns this project\./)).toBeTruthy();
  expect(card().queryByRole("button")).toBeNull();
  expect(sharing().getByText("Only the owner changes who has access.")).toBeTruthy();
  expect(sharing().queryByRole("button")).toBeNull();
});

test("the owner hands a project over to a user who is picked", async () => {
  giveProject({ owner: ROBIN, remote: "https://git.example.org/cars.git" });
  giveMembers();
  await open();
  expect(card().getByText("You own this project.")).toBeTruthy();
  await press("Hand over");
  // What it means stands there before anything is sent.
  expect(card().getByText(/^You keep writing access/).textContent).toContain(
    "until the new owner ends it. You can then set the agents to work, and you change no" +
      " setting.",
  );
  expect(card().getByText(/^The credential for the Git server is removed\./).textContent).toMatch(
    /If the repository is private, the next run fails until somebody enters a new one\.$/,
  );
  const field = card().getByLabelText<HTMLSelectElement>("New owner");
  expect([...field.options].map(({ text }) => text)).toEqual(["Pick a user", "Kim"]);
  await press("Hand the project over");
  expect(server.sent).toEqual([]);

  fireEvent.change(field, { target: { value: "u2" } });
  const path = `${PATH}/owner`;
  const detail = "There is no such user, or the user is switched off.";
  server.answers.set(path, { status: 409, body: { detail } });
  await press("Hand the project over");
  expect(card().getByRole("alert").textContent).toBe(detail);
  server.answers.delete(path);
  giveProject({ owner: KIM, access: "write" });
  giveMembers(ROBIN);
  await press("Hand the project over");
  expect(server.sent.at(-1)).toEqual({ method: "PUT", path, body: { user_id: "u2" } });
  await tell({ what: "project", project_id: "parking" });
  expect(card().getByText(/^Kim owns this project\./)).toBeTruthy();
  expect(card().queryByRole("button")).toBeNull();
  // The list of who has access is loaded again with the new owner.
  expect(sharing().getByText("Kim owns this project.")).toBeTruthy();
  expect(sharing().getByRole("list", { name: "Users with access" }).textContent).toContain(
    "You",
  );
  expect(sharing().queryByRole("button")).toBeNull();
});

test("a list of users that cannot be loaded is said at the choice of the next owner", async () => {
  server.gives.delete("/api/users/active");
  giveProject({ owner: ROBIN });
  await open();
  await press("Hand over");
  expect(card().getByRole("alert").textContent).toContain("could not be loaded");
  const field = card().getByLabelText<HTMLSelectElement>("New owner");
  expect([...field.options].map(({ text }) => text)).toEqual(["Pick a user"]);
});

test("a project without a remote has no credential to speak of", async () => {
  giveProject({ owner: ROBIN });
  await open();
  await press("Hand over");
  expect(card().queryByText(/credential/)).toBeNull();
  await press("Cancel");
  expect(card().getByRole("button", { name: "Hand over" })).toBeTruthy();
  expect(server.sent).toEqual([]);
});

test("the list says whose each project is, and whether an own one is shared", async () => {
  const projects = [
    aProjectInList("parking", { owner: ROBIN }),
    aProjectInList("boats", { owner: ROBIN, shared: true }),
    aProjectInList("trains", { owner: KIM, access: "read", shared: true }),
    aProjectInList("garage", { owner: KIM, access: "write", shared: true }),
  ];
  server.gives.set("/api/overview/projects", aProjectList(projects));
  await open("#/overview");
  const tiles = within(screen.getByRole("region", { name: "Projects" })).getAllByRole("link");
  const line = /Private|Shared|Belongs to Kim/;
  expect(tiles.map((tile) => line.exec(tile.textContent)?.[0])).toEqual([
    "Private",
    "Shared",
    "Belongs to Kim",
    "Belongs to Kim",
  ]);
});
