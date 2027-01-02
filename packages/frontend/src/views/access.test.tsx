// Who is shown which act.

import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import type { Chat } from "../api/types";
import { aProject } from "../live/fakeServer";
import { AccessTo, May, MayDoAll, OnlyReading } from "./access";
import type { Access } from "./access";

afterEach(cleanup);

const PROJECT = aProject("parking", { owner: { id: "u2", name: "Kim" } });

const CHAT: Chat = {
  id: "c1",
  title: "Tide tables",
  opened_at: "2026-09-18T10:00:00Z",
  opened_by_user: { id: "u2", name: "Kim" },
  access: "read",
  runs: [],
};

function Acts() {
  return (
    <>
      <May act="operate" otherwise={<OnlyReading />}>
        <button>Send</button>
      </May>
      <May act="own">
        <button>Remove</button>
      </May>
    </>
  );
}

function shown(at: Parameters<typeof AccessTo>[0]["at"]) {
  render(
    <AccessTo at={at}>
      <Acts />
    </AccessTo>,
  );
  return screen.queryAllByRole("button").map((one) => one.textContent);
}

function shownTo(access: Access) {
  return shown({ ...PROJECT, access });
}

test.each<[Access, string[]]>([
  ["owner", ["Send", "Remove"]],
  ["write", ["Send"]],
  ["read", []],
])("who is %s of a project is shown these acts", (access, acts) => {
  expect(shownTo(access)).toEqual(acts);
});

test("who only reads is told so, with the owner, in the place of a text field", () => {
  shownTo("read");
  expect(screen.getByText("You can read this project. Kim owns it.")).toBeTruthy();
});

test("a chat says it in the same words", () => {
  shown(CHAT);
  expect(screen.getByText("You can read this chat. Kim owns it.")).toBeTruthy();
});

test("the access at a chat is the one that the chat names", () => {
  expect(shown({ ...CHAT, access: "write" })).toEqual(["Send"]);
});

test("while the project loads, nothing is shown and nothing is said", () => {
  expect(shown(null)).toEqual([]);
  expect(screen.queryByText(/You can read/)).toBeNull();
});

test("outside of a place nobody may do anything", () => {
  render(<Acts />);
  expect(screen.queryByRole("button")).toBeNull();
});

test("what the server has chosen for a person is shown with every act", () => {
  render(
    <MayDoAll>
      <Acts />
    </MayDoAll>,
  );
  expect(screen.getAllByRole("button")).toHaveLength(2);
});
