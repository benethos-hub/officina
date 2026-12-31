import { expect, test } from "vitest";
import { sayOutcome } from "./outcome";

const NOTHING = {
  kind: "request_to_merge",
  commit: null,
  number: null,
  address: null,
  missing: null,
} as const;

test("a request to merge has its number, and no text says that it is open", () => {
  const said = sayOutcome({ ...NOTHING, commit: "a".repeat(40), number: 12 });
  expect(said).toBe("Request to merge 12 is at the remote.");
});

test("a branch without a request says so", () => {
  const said = sayOutcome({ ...NOTHING, commit: "a".repeat(40) });
  expect(said).toBe("The branch is at the remote.");
});

test.each([
  ["no_request", /no request to merge/],
  ["not_pushed", /not at the remote/],
  ["remote_silent", /did not say/],
] as const)("%s says what is missing", (missing, words) => {
  expect(sayOutcome({ ...NOTHING, missing })).toMatch(words);
});
