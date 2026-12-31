import { expect, test } from "vitest";

import { MAX_BRANCH, MAX_REMOTE, MAX_REPOSITORY, whyNot } from "./repositoryRule";

test("nothing is said of fields that are empty or right", () => {
  expect(whyNot({})).toBeNull();
  expect(whyNot({ repository: "", branch: "", remote: "" })).toBeNull();
  expect(
    whyNot({
      repository: "Parking_2.git",
      branch: "release/2.x+fix",
      remote: "https://git.example.org:8443/team/parking.git",
    }),
  ).toBeNull();
  expect(whyNot({ remote: "http://git.example.org/~team/a%20b" })).toBeNull();
});

test("the name of a repository is one word", () => {
  for (const repository of ["a folder", "-first", "up/down", "two..points", "h\u00f6he"]) {
    expect(whyNot({ repository })).toMatch(/is no name of a repository\. A name is one word/);
  }
  expect(whyNot({ repository: "a".repeat(MAX_REPOSITORY) })).toBeNull();
  expect(whyNot({ repository: "a".repeat(MAX_REPOSITORY + 1) })).toBe(
    "The name of a repository has at most 100 characters.",
  );
});

test("the name of a branch is one that the server and Git take", () => {
  expect(whyNot({ branch: "a branch" })).toMatch(/^"a branch" is no name of a branch\./);
  expect(whyNot({ branch: "-first" })).toMatch(/is no name of a branch/);
  for (const branch of ["a//b", "a/", "a/.b", "a.", "a/b.lock", "a..b", ".a"]) {
    expect(whyNot({ branch }), branch).toMatch(/^Git takes no branch with the name|is no name/);
  }
  expect(whyNot({ branch: "a//b" })).toMatch(/^Git takes no branch with the name "a\/\/b"\./);
  expect(whyNot({ branch: "a".repeat(MAX_BRANCH + 1) })).toBe(
    "The name of a branch has at most 250 characters.",
  );
});

test("the address of a remote is said in words, not as a pattern", () => {
  expect(whyNot({ remote: "git@example.org:team/parking.git" })).toBe(
    "The address of a remote begins with http:// or https://.",
  );
  expect(whyNot({ remote: "https://someone:word@git.example.org/team/parking" })).toMatch(
    /^The address holds a name or a password\./,
  );
  const noPath = /^The address names a host and the path of the repository/;
  for (const remote of [
    "https://git.example.org",
    "https://git.example.org/",
    "https://git.example.org/team/",
    "https://git.example.org/team/parking?ref=main",
    "https://git.example.org/a b",
    "https://-git.example.org/a",
  ]) {
    expect(whyNot({ remote }), remote).toMatch(noPath);
  }
  expect(whyNot({ remote: "https://git.example.org/team/../other" })).toMatch(
    /^The address leads to another place than it says\./,
  );
  expect(whyNot({ remote: `https://git.example.org/${"a".repeat(MAX_REMOTE)}` })).toBe(
    "The address of a remote has at most 500 characters.",
  );
});

test("the first field that is wrong is the one that is named", () => {
  expect(whyNot({ repository: "a b", branch: "c d", remote: "x" })).toMatch(/repository/);
  expect(whyNot({ repository: "a", branch: "c d", remote: "x" })).toMatch(/branch/);
});
