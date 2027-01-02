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

test("the owner hands a project over to a user who is picked", async () => {
  giveProject({ owner: ROBIN, remote: "https://git.example.org/cars.git" });
  await open();
  expect(card().getByText("You own this project.")).toBeTruthy();
  await press("Hand over");
  // What it means stands there before anything is sent.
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
  giveProject({ owner: KIM });
  await press("Hand the project over");
  expect(server.sent.at(-1)).toEqual({ method: "PUT", path, body: { user_id: "u2" } });
  await tell({ what: "project", project_id: "parking" });
  expect(card().getByText(/^Kim owns this project\./)).toBeTruthy();
  expect(card().queryByRole("button")).toBeNull();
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

test("the list says whose each project is", async () => {
  const projects = [
    aProjectInList("parking", { owner: ROBIN }),
    aProjectInList("trains", { owner: KIM }),
  ];
  server.gives.set("/api/overview/projects", aProjectList(projects));
  await open("#/overview");
  const tiles = within(screen.getByRole("region", { name: "Projects" })).getAllByRole("link");
  expect(tiles.map((tile) => /Belongs to (you|Kim)/.exec(tile.textContent)?.[1])).toEqual([
    "you",
    "Kim",
  ]);
});
