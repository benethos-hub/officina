import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { Content, FakeServer, settle } from "./fakeServer";
import { useOwnAddress } from "./ownAddress";

let server: FakeServer;
let made: Blob[];
let given: string[];

beforeEach(() => {
  server = new FakeServer();
  made = [];
  given = [];
  URL.createObjectURL = (content: Blob) => {
    made.push(content);
    return `blob:${String(made.length)}`;
  };
  URL.revokeObjectURL = (address) => {
    given.push(address);
  };
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function Shown({ address }: { address: string }) {
  const own = useOwnAddress(address, "application/pdf");
  return <p>{own === undefined ? "on its way" : (own ?? "not there")}</p>;
}

test("a file gets an address of its own for as long as somebody looks at it", async () => {
  // The file is a page that calls itself something else. The type is that of the caller.
  server.gives.set("/a.pdf", new Content("<script>alert(1)</script>"));
  server.gives.set("/b.pdf", new Content("b"));
  const { rerender, unmount } = render(<Shown address="/a.pdf" />);
  expect(screen.getByText("on its way")).toBeTruthy();
  await settle();
  expect(screen.getByText("blob:1")).toBeTruthy();
  expect(made.map(({ type, size }) => [type, size])).toEqual([["application/pdf", 25]]);
  expect(given).toEqual([]);

  rerender(<Shown address="/b.pdf" />);
  // What was loaded before is not shown under another address.
  expect(screen.getByText("on its way")).toBeTruthy();
  expect(given).toEqual(["blob:1"]);
  await settle();
  expect(screen.getByText("blob:2")).toBeTruthy();
  unmount();
  expect(given).toEqual(["blob:1", "blob:2"]);
});

test("a file that could not be loaded has none", async () => {
  render(<Shown address="/gone.pdf" />);
  await settle();
  expect(screen.getByText("not there")).toBeTruthy();
  cleanup();
  vi.stubGlobal("fetch", () => Promise.reject(new TypeError("no connection")));
  render(<Shown address="/a.pdf" />);
  await settle();
  expect(screen.getByText("not there")).toBeTruthy();
  expect(made).toEqual([]);
});

test("a file that nobody waits for any more gets none", async () => {
  server.gives.set("/a.pdf", new Content("a"));
  const { unmount } = render(<Shown address="/a.pdf" />);
  unmount();
  await settle();
  expect(made).toEqual([]);
});
