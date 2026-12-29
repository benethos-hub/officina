import { expect, test } from "vitest";

import { MAX_FOLDERS, namesOf, whyNot } from "./folderNames";

test("the names stand one in each line, and empty lines are left out", () => {
  expect(namesOf(" plans \n\n\n  Contracts_2026\n")).toEqual(["plans", "Contracts_2026"]);
  expect(namesOf("")).toEqual([]);
});

test("names that the server takes are taken", () => {
  expect(whyNot([])).toBeNull();
  expect(whyNot(["plans", "Contracts_2026", "a.b-c", "9"])).toBeNull();
  const many = Array.from({ length: MAX_FOLDERS }, (_, at) => `folder-${String(at)}`);
  expect(whyNot(many)).toBeNull();
  expect(whyNot([...many, "one-more"])).toBe("A project names at most 20 folders.");
});

test("a name that the server refuses is refused with a reason", () => {
  expect(whyNot(["my plans"])).toMatch(/^"my plans" is no name of a folder/);
  expect(whyNot(["plans/2026"])).toMatch(/is no name of a folder/);
  expect(whyNot([".hidden"])).toMatch(/is no name of a folder/);
  expect(whyNot(["a..b"])).toMatch(/is no name of a folder/);
  expect(whyNot(["plans", "Temp"])).toBe(
    '"Temp" is the name of a part of a workplace. A folder needs another one.',
  );
  expect(whyNot(["working-copy"])).toMatch(/part of a workplace/);
  expect(whyNot(["skills"])).toMatch(/part of a workplace/);
  expect(whyNot(["plans", "notes", "plans"])).toBe("A name stands there twice.");
  expect(whyNot(["a".repeat(101)])).toBe("A name has at most 100 characters.");
});
