import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { FakeSocket, installFakeSocket } from "./fakeSocket";
import { connect } from "./live";

beforeEach(() => {
  vi.useFakeTimers();
  installFakeSocket();
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

function handlers() {
  return { opened: vi.fn(), message: vi.fn(), lost: vi.fn(), refused: vi.fn() };
}

test("a lost connection is joined again with the path of that moment", () => {
  let position = 1;
  const given = handlers();
  connect(() => `/api/live?after=${String(position)}`, given);
  expect(FakeSocket.last.url).toBe("ws://localhost:3000/api/live?after=1");

  position = 7;
  FakeSocket.last.end(1006);
  expect(given.lost).toHaveBeenCalledOnce();
  expect(FakeSocket.all).toHaveLength(1);
  vi.advanceTimersByTime(500);
  expect(FakeSocket.all).toHaveLength(2);
  expect(FakeSocket.last.url).toBe("ws://localhost:3000/api/live?after=7");
});

test("the wait grows with each attempt that fails, up to a limit", () => {
  connect(() => "/api/live", handlers());
  for (const wait of [500, 1000, 2000, 4000, 8000, 10_000, 10_000]) {
    const attempts = FakeSocket.all.length;
    FakeSocket.last.end(1006);
    vi.advanceTimersByTime(wait - 1);
    expect(FakeSocket.all).toHaveLength(attempts);
    vi.advanceTimersByTime(1);
    expect(FakeSocket.all).toHaveLength(attempts + 1);
  }
});

test("a load that fails after opening counts as a lost connection", async () => {
  const given = handlers();
  given.opened.mockRejectedValue(new Error("no list"));
  connect(() => "/api/live", given);
  FakeSocket.last.onopen?.();
  await vi.advanceTimersByTimeAsync(0);
  expect(FakeSocket.last.closed).toBe(true);
  expect(given.lost).toHaveBeenCalledOnce();
});

test("a code of the server ends the connection for good", () => {
  const given = handlers();
  connect(() => "/api/live", given);
  FakeSocket.last.end(4404);
  vi.advanceTimersByTime(60_000);
  expect(given.refused).toHaveBeenCalledWith(4404);
  expect(given.lost).not.toHaveBeenCalled();
  expect(FakeSocket.all).toHaveLength(1);
});

test("nothing is joined again after the end", () => {
  const given = handlers();
  const end = connect(() => "/api/live", given);
  end();
  vi.advanceTimersByTime(60_000);
  expect(FakeSocket.last.closed).toBe(true);
  expect(FakeSocket.all).toHaveLength(1);
  expect(given.lost).not.toHaveBeenCalled();
});
