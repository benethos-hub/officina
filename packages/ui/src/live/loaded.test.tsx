import { act, cleanup, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { ChangesProvider } from "./changes";
import { FakeServer, aRun, join, settle, tell } from "./fakeServer";
import { FakeSocket } from "./fakeSocket";
import { useLoaded } from "./loaded";

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

function load(path = "/api/runs?alone=true") {
  return renderHook(
    () => useLoaded<unknown>(path, (change) => change.what === "run"),
    { wrapper: ChangesProvider },
  );
}

test("a change that concerns it loads it again, and another one does not", async () => {
  const { result } = load();
  expect(result.current.data).toBeNull();
  await join();
  expect(result.current.data).toEqual([]);
  server.gives.set("/api/runs?alone=true", [aRun("a")]);
  await tell({ what: "project" });
  expect(result.current.data).toEqual([]);
  await tell({ what: "run" });
  expect(result.current.data).toEqual([aRun("a")]);
  expect(server.asked).toHaveLength(2);
});

test("many changes during a load bring one more load", async () => {
  load();
  await join();
  act(() => {
    for (let count = 0; count < 5; count += 1) {
      FakeSocket.to("/api/live/changes").send({ what: "run" });
    }
  });
  await settle();
  expect(server.asked).toHaveLength(3);
});

test("after a lost connection it is loaded again, and the old one stays till then", async () => {
  const { result } = load();
  await join();
  server.gives.set("/api/runs?alone=true", [aRun("a")]);
  vi.useFakeTimers({ toFake: ["setTimeout"] });
  act(() => {
    FakeSocket.to("/api/live/changes").end(1006);
    vi.advanceTimersByTime(1_000);
  });
  vi.useRealTimers();
  expect(result.current.data).toEqual([]);
  await join();
  expect(result.current.data).toEqual([aRun("a")]);
});

test("what the server does not know is said", async () => {
  const { result } = load("/api/runs/b");
  await join();
  expect(result.current).toEqual({ data: null, unknown: true });
});

test("a load that failed is tried again", async () => {
  const { result } = load();
  const answer = globalThis.fetch;
  vi.stubGlobal("fetch", () => Promise.reject(new TypeError("away")));
  vi.useFakeTimers({ toFake: ["setTimeout"] });
  await act(async () => {
    FakeSocket.to("/api/live/changes").onopen?.();
    await Promise.resolve();
  });
  await act(() => Promise.resolve());
  vi.stubGlobal("fetch", answer);
  act(() => {
    vi.advanceTimersByTime(3_000);
  });
  vi.useRealTimers();
  await settle();
  expect(result.current.data).toEqual([]);
});
