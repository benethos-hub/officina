// What stands where a list of users or of projects cannot be loaded.

import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { App } from "../App";
import { FakeServer, aChatPage, join } from "../live/fakeServer";
import { UserContext } from "../live/session";

const ROBIN = { id: "u1", name: "Robin", role: "administrator" } as const;
const SAID = "This could not be loaded. Load the page again.";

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
  render(
    <UserContext value={ROBIN}>
      <App />
    </UserContext>,
  );
  await join();
}

function page() {
  return within(screen.getByRole("main"));
}

function bar() {
  return within(screen.getByRole("complementary"));
}

test.each(["#/users", "#/users/u2"])("%s says that the users cannot be loaded", async (at) => {
  await open(at);
  expect(page().getByRole("alert").textContent).toBe(SAID);
  expect(page().queryByText("The users are loading.")).toBeNull();
});

test("the menu of the projects says so, and not that there is no project", async () => {
  server.gives.delete("/api/projects");
  await open("#/chats");
  fireEvent.click(bar().getByRole("button", { name: /Choose a project/ }));
  const menu = within(bar().getByRole("group", { name: "Change the project" }));
  expect(menu.getByRole("alert").textContent).toBe(SAID);
  expect(menu.queryByText("There is no project yet.")).toBeNull();
});

test("the overview says that its lists cannot be loaded, and not that nothing waits", async () => {
  server.gives.delete("/api/overview/projects");
  server.gives.delete("/api/waiting/lines");
  server.gives.set("/api/chats", aChatPage([]));
  await open("#/overview");
  expect(page().getAllByRole("alert").map((one) => one.textContent)).toEqual([SAID, SAID]);
  expect(page().queryByText("Nothing waits for you.")).toBeNull();
  expect(page().queryByText("The projects are loading.")).toBeNull();
});
