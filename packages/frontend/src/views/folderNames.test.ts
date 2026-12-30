import { expect, test } from "vitest";

import { whyNot } from "./folderNames";

test("a name that the server takes is taken", () => {
  for (const name of ["plans", "Contracts_2026", "a.b-c", "9"]) {
    expect(whyNot(name, ["notes"])).toBeNull();
  }
  // Nobody is told off for a field that is still empty.
  expect(whyNot("", [])).toBeNull();
});

test("a name that the server refuses is refused with a reason", () => {
  expect(whyNot("my plans", [])).toMatch(/^"my plans" is no name of a folder/);
  expect(whyNot("plans/2026", [])).toMatch(/is no name of a folder/);
  expect(whyNot(".hidden", [])).toMatch(/is no name of a folder/);
  expect(whyNot("a..b", [])).toMatch(/is no name of a folder/);
  expect(whyNot("Temp", [])).toBe(
    '"Temp" is the name of a part of a workplace. A folder needs another one.',
  );
  expect(whyNot("working-copy", [])).toMatch(/part of a workplace/);
  expect(whyNot("skills", [])).toMatch(/part of a workplace/);
  expect(whyNot("plans", ["plans", "notes"])).toBe("The project has a folder plans already.");
  expect(whyNot("a".repeat(101), [])).toBe("A name has at most 100 characters.");
});
