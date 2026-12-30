import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { onSignInNeeded, signInNeeded, signedInAnew } from "../api/ask";
import { FakeSocket, installFakeSocket } from "./fakeSocket";
import { connect } from "./live";

beforeEach(() => {
  vi.useFakeTimers();
  installFakeSocket();
});

const ends: (() => void)[] = [];

/** Connect until the test is over, or until it ends the connection itself. */
function begin(...given: Parameters<typeof connect>) {
  const end = connect(...given);
  ends.push(end);
  return end;
}

afterEach(() => {
  for (const end of ends.splice(0)) end();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

function handlers() {
  return { opened: vi.fn(), message: vi.fn(), lost: vi.fn(), refused: vi.fn() };
}

test("a lost connection is joined again with the path of that moment", () => {
  let position = 1;
  const given = handlers();
  begin(() => `/api/live?after=${String(position)}`, given);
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
  begin(() => "/api/live", handlers());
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
  begin(() => "/api/live", given);
  FakeSocket.last.onopen?.();
  await vi.advanceTimersByTimeAsync(0);
  expect(FakeSocket.last.closed).toBe(true);
  expect(given.lost).toHaveBeenCalledOnce();
});

test("a code of the server ends the connection for good", () => {
  const given = handlers();
  begin(() => "/api/live", given);
  FakeSocket.last.end(4404);
  vi.advanceTimersByTime(60_000);
  expect(given.refused).toHaveBeenCalledWith(4404);
  expect(given.lost).not.toHaveBeenCalled();
  expect(FakeSocket.all).toHaveLength(1);
});

test("nothing is joined again after the end", () => {
  const given = handlers();
  const end = begin(() => "/api/live", given);
  end();
  vi.advanceTimersByTime(60_000);
  expect(FakeSocket.last.closed).toBe(true);
  expect(FakeSocket.all).toHaveLength(1);
  expect(given.lost).not.toHaveBeenCalled();
});

test("a connection whose session ended waits for a new sign-in and says so", () => {
  const given = handlers();
  const needed = vi.fn();
  const endNeeded = onSignInNeeded(needed);
  const end = begin(() => "/api/live", given);
  FakeSocket.last.end(4401);
  expect(needed).toHaveBeenCalledOnce();
  expect(given.lost).toHaveBeenCalledOnce();
  expect(given.refused).not.toHaveBeenCalled();
  vi.advanceTimersByTime(60_000);
  expect(FakeSocket.all).toHaveLength(1);

  signedInAnew();
  expect(FakeSocket.all).toHaveLength(2);
  end();
  endNeeded();
  signedInAnew();
  expect(FakeSocket.all).toHaveLength(2);
});

test("a request that needs a sign-in ends the connection too, also between two attempts", () => {
  const given = handlers();
  const end = begin(() => "/api/live", given);
  signInNeeded();
  expect(FakeSocket.last.closed).toBe(true);
  // Another request says the same.
  signInNeeded();
  expect(given.lost).toHaveBeenCalledOnce();
  signedInAnew();
  expect(FakeSocket.all).toHaveLength(2);

  FakeSocket.last.end(1006);
  signInNeeded();
  vi.advanceTimersByTime(60_000);
  expect(FakeSocket.all).toHaveLength(2);
  end();
});
