import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Project } from "../api/types";
import { App } from "../App";
import { FakeServer, aProject, join, settle, tell } from "../live/fakeServer";

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

const PATH = "/api/projects/parking";

function giveProject(changes: Partial<Project> = {}) {
  server.gives.set(PATH, aProject("parking", changes));
}

async function open() {
  window.location.hash = "#/projects/parking/instructions";
  render(<App />);
  await join();
}

function page() {
  return within(screen.getByRole("main"));
}

function fill(value: string) {
  fireEvent.change(page().getByRole("textbox", { name: "Instructions" }), { target: { value } });
}

async function press(name: string) {
  fireEvent.click(page().getByRole("button", { name }));
  await settle();
}

test("the instructions of a project are changed", async () => {
  giveProject({ instructions: "Write English.\nTest first." });
  await open();
  expect(document.title).toBe("Instructions of parking - Officina");
  expect(page().getByText(/Write English/).className).toBe("written");
  await press("Edit");
  fill("Write German.");
  await press("Keep");
  expect(server.sent).toEqual([
    { method: "PATCH", path: PATH, body: { instructions: "Write German." } },
  ]);
  giveProject({ instructions: "Write German." });
  await tell({ what: "project", project_id: "parking" });
  expect(page().getByText("Write German.")).toBeTruthy();
});

test("a draft of the instructions can be dropped", async () => {
  giveProject();
  await open();
  await press("Edit");
  fill("Write German.");
  await press("Cancel");
  expect(page().getByText(/^None yet\. Write here what holds/)).toBeTruthy();
  expect(server.sent).toEqual([]);
});
