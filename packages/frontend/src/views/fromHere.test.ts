import { afterEach, expect, test } from "vitest";

import { fromHere } from "./fromHere";

afterEach(() => {
  window.location.hash = "";
});

test("the way leads on from the page that was open, and with a replaced one not back", () => {
  window.location.hash = "#/chats/new";
  const before = window.history.length;
  fromHere()("#/chats/c1", "replace");
  expect(window.location.hash).toBe("#/chats/c1");
  expect(window.history.length).toBe(before);
  fromHere()("#/users");
  expect(window.location.hash).toBe("#/users");
  expect(window.history.length).toBe(before + 1);
});

test("whoever went to another page stays there", () => {
  window.location.hash = "#/chats/new";
  const go = fromHere();
  window.location.hash = "#/overview";
  go("#/chats/c1", "replace");
  go("#/users");
  expect(window.location.hash).toBe("#/overview");
});
