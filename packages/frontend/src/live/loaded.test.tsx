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

function load(path = "/api/runs?at_work=true") {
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
  server.gives.set("/api/runs?at_work=true", [aRun("a")]);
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

test("a page that learns of a change itself has it loaded again", async () => {
  const { result, rerender } = renderHook(
    ({ stand }) => useLoaded<unknown>("/api/runs?at_work=true", () => false, { stand }),
    { wrapper: ChangesProvider, initialProps: { stand: 0 } },
  );
  rerender({ stand: 1 });
  await join();
  expect(server.asked).toHaveLength(1);
  server.gives.set("/api/runs?at_work=true", [aRun("a")]);
  // Many of them during one load bring one more load.
  for (const stand of [2, 3, 4]) rerender({ stand });
  expect(result.current.data).toEqual([]);
  await settle();
  expect(result.current.data).toEqual([aRun("a")]);
  expect(server.asked).toHaveLength(3);
});

test("after a lost connection it is loaded again, and the old one stays till then", async () => {
  const { result } = load();
  await join();
  server.gives.set("/api/runs?at_work=true", [aRun("a")]);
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

test("what the server cannot read is not asked for again and again", async () => {
  const asked = vi.fn(() => Promise.resolve(new Response(null, { status: 422 })));
  vi.stubGlobal("fetch", asked);
  const { result } = load("/api/projects/a/threads/page?state=newer");
  vi.useFakeTimers({ toFake: ["setTimeout"] });
  await act(async () => {
    FakeSocket.to("/api/live/changes").onopen?.();
    await Promise.resolve();
  });
  act(() => {
    vi.advanceTimersByTime(10_000);
  });
  vi.useRealTimers();
  await settle();
  expect(result.current).toEqual({ data: null, unknown: true });
  expect(asked).toHaveBeenCalledTimes(1);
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

test("an answer to an older path never replaces the answer to a newer one", async () => {
  const answers = new Map<string, (data: unknown) => void>();
  vi.stubGlobal(
    "fetch",
    (path: string) =>
      new Promise<Response>((resolve) => {
        answers.set(path, (data) => {
          resolve(Response.json(data));
        });
      }),
  );
  const { result, rerender } = renderHook(
    ({ path }) => useLoaded<string>(path, () => false),
    { wrapper: ChangesProvider, initialProps: { path: "/api/search?text=a" } },
  );
  act(() => FakeSocket.to("/api/live/changes").onopen?.());
  rerender({ path: "/api/search?text=ab" });
  // The answers arrive in the wrong order.
  answers.get("/api/search?text=ab")?.("newer");
  await settle();
  expect(result.current.data).toBe("newer");
  answers.get("/api/search?text=a")?.("older");
  await settle();
  expect(result.current.data).toBe("newer");
});

test("what was loaded stays while another path loads, and a known one is known again", async () => {
  server.gives.set("/api/threads/a", "a");
  const { result, rerender } = renderHook(
    ({ path }) => useLoaded<string>(path, () => false),
    { wrapper: ChangesProvider, initialProps: { path: "/api/threads/none" } },
  );
  await join();
  expect(result.current).toEqual({ data: null, unknown: true });
  rerender({ path: "/api/threads/a" });
  await settle();
  expect(result.current).toEqual({ data: "a", unknown: false });
});

test("a number that is kept stands there at once on the next page, until the new one", async () => {
  /** Leave the page before, and open the next one. */
  function next(keep = true) {
    cleanup();
    return renderHook(() => useLoaded<number>("/api/count", () => false, { keep }), {
      wrapper: ChangesProvider,
    }).result;
  }
  server.gives.set("/api/count", 3);
  const first = next();
  expect(first.current.data).toBeNull();
  await join();
  expect(first.current.data).toBe(3);
  server.gives.set("/api/count", 4);
  expect(next(false).current.data).toBeNull();
  const second = next();
  expect(second.current.data).toBe(3);
  await join();
  expect(second.current.data).toBe(4);
  // What the server does not know any more is not kept.
  server.gives.delete("/api/count");
  const third = next();
  expect(third.current.data).toBe(4);
  await join();
  expect(third.current).toEqual({ data: null, unknown: true });
  expect(next().current.data).toBeNull();
});

test("without a path it waits until the page has one", async () => {
  const { result, rerender } = renderHook(
    ({ path }) => useLoaded<unknown>(path, () => false),
    { wrapper: ChangesProvider, initialProps: { path: null as string | null } },
  );
  await join();
  expect(server.asked).toHaveLength(0);
  rerender({ path: "/api/runs?at_work=true" });
  await settle();
  expect(result.current.data).toEqual([]);
});
