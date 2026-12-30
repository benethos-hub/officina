import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { readBeginning, useBeginning } from "./beginning";
import { Content, FakeServer, settle } from "./fakeServer";

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const read = (most: number) => readBeginning("/a.txt", most, new AbortController().signal);

/** Answer with a body whose parts come one by one. Say whether the rest was given up. */
function inParts(...parts: Uint8Array<ArrayBuffer>[]): { cancelled: boolean } {
  const told = { cancelled: false };
  const body = new ReadableStream<Uint8Array<ArrayBuffer>>({
    pull(to) {
      const part = parts.shift();
      if (part === undefined) to.close();
      else to.enqueue(part);
    },
    cancel() {
      told.cancelled = true;
    },
  });
  vi.stubGlobal("fetch", () => Promise.resolve(new Response(body)));
  return told;
}

const bytes = (text: string) => new TextEncoder().encode(text);

test("a short text is read to its end", async () => {
  server.gives.set("/a.txt", new Content("One.\nTwo."));
  expect(await read(100)).toEqual({ text: "One.\nTwo.", whole: true });
  expect(await read(9)).toEqual({ text: "One.\nTwo.", whole: true });
  server.gives.set("/a.txt", new Content(""));
  expect(await read(100)).toEqual({ text: "", whole: true });
});

test("of a long text the beginning is read, and the rest is given up", async () => {
  const told = inParts(bytes("abc"), bytes("defgh"), bytes("ijk"), bytes("lmn"));
  expect(await read(5)).toEqual({ text: "abcde", whole: false });
  expect(told.cancelled).toBe(true);
});

test("a letter that lies in two parts stays whole, and one that is cut is left out", async () => {
  const parts = bytes("für ä");
  inParts(parts.slice(0, 2), parts.slice(2));
  expect(await read(100)).toEqual({ text: "für ä", whole: true });
  inParts(parts);
  expect(await read(6)).toEqual({ text: "für ", whole: false });
});

test("a file that holds no text and one that is not there have no beginning", async () => {
  server.gives.set("/a.txt", new Content(new Uint8Array([97, 0, 98])));
  expect(await read(100)).toBeNull();
  server.gives.delete("/a.txt");
  expect(await read(100)).toBeNull();
});

function Shown({ address }: { address: string | null }) {
  const { beginning, failed } = useBeginning(address, 3);
  return <p>{failed ? "failed" : (beginning?.text ?? "loading")}</p>;
}

test("a page shows the beginning of the file that it asks for now", async () => {
  server.gives.set("/a.txt", new Content("first"));
  server.gives.set("/b.txt", new Content("second"));
  const { rerender } = render(<Shown address={null} />);
  await settle();
  expect(server.asked).toEqual([]);
  rerender(<Shown address="/a.txt" />);
  expect(screen.getByText("loading")).toBeTruthy();
  await settle();
  expect(screen.getByText("fir")).toBeTruthy();
  // What was read before is not shown under another address.
  rerender(<Shown address="/b.txt" />);
  expect(screen.getByText("loading")).toBeTruthy();
  await settle();
  expect(screen.getByText("sec")).toBeTruthy();
});

test("a page says when nothing can be read", async () => {
  const { rerender } = render(<Shown address="/a.txt" />);
  await settle();
  expect(screen.getByText("failed")).toBeTruthy();
  vi.stubGlobal("fetch", () => Promise.reject(new Error("no connection")));
  rerender(<Shown address="/b.txt" />);
  await settle();
  expect(screen.getByText("failed")).toBeTruthy();
});
