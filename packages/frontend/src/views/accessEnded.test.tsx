// A page that is open when the access of its reader ends.

import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { App } from "../App";
import { FakeServer, aProject, aThread, join, settle } from "../live/fakeServer";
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
])("%s then looks like a page that does not exist", async (address, what) => {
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
});
