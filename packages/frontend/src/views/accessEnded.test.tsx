// A page that is open when the access of its reader ends, or when a writer becomes one.

import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { App } from "../App";
import { FakeServer, aProject, aThread, join, settle, tell } from "../live/fakeServer";
import { FakeSocket } from "../live/fakeSocket";

/** The code with which the server closes the connections of one who lost an access. */
const JOIN_AGAIN = 1000;

let server: FakeServer;

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  server = new FakeServer();
  server.gives.set("/api/projects/parking", aProject("parking", { access: "read" }));
  server.gives.set("/api/threads/cars", aThread("cars"));
  server.gives.set("/api/threads/cars/runs", []);
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
  window.location.hash = "";
});

test.each([
  ["#/projects/parking", "project"],
  ["#/projects/parking/threads", "project"],
  ["#/projects/parking/instructions", "project"],
  ["#/projects/parking/memory", "project"],
  ["#/projects/parking/attachments", "project"],
  ["#/projects/parking/skills", "project"],
  ["#/projects/parking/results", "project"],
  ["#/projects/parking/settings", "project"],
  ["#/threads/cars", "thread"],
])("%s then looks like a page that does not exist", looksGoneAfterwards);

test("the page of one who writes ends in the same way", async () => {
  server.gives.set("/api/projects/parking", aProject("parking", { access: "write" }));
  await looksGoneAfterwards("#/threads/cars", "thread");
});

async function looksGoneAfterwards(address: string, what: string) {
  window.location.hash = address;
  render(<App />);
  await join();
  const gone = `The server knows no ${what} with this id.`;
  expect(screen.queryByText(gone)).toBeNull();

  server.gives.delete("/api/projects/parking");
  server.gives.delete("/api/threads/cars");
  act(() => {
    FakeSocket.to("/api/live/changes").end(JOIN_AGAIN);
  });
  await act(() => vi.advanceTimersByTimeAsync(1_000));
  await join();
  await settle();
  expect(screen.getByText(gone)).toBeTruthy();
}

// A changed access closes no connection. The server tells that the project changed.
test("who writes and is set back to reading loses the field of an open page", async () => {
  server.gives.set("/api/projects/parking", aProject("parking", { access: "write" }));
  window.location.hash = "#/threads/cars";
  render(<App />);
  await join();
  expect(screen.getByRole("textbox", { name: "The next task" })).toBeTruthy();

  server.gives.set("/api/projects/parking", aProject("parking", { access: "read" }));
  await tell({ what: "project", project_id: "parking" });
  expect(screen.queryByRole("textbox")).toBeNull();
  expect(screen.getByText("You can read this project. Ada owns it.")).toBeTruthy();
});
