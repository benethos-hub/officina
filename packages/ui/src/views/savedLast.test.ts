import { expect, test } from "vitest";

import { aFile } from "../live/fakeServer";
import { newestOfEach } from "./savedLast";

test("of each name the newest version is kept, in the order of saving", () => {
  const saved = (name: string, version: number, second: string) =>
    aFile(name, { version, saved_at: `2026-01-02T03:04:${second}Z` });
  const files = [
    saved("a.md", 1, "01"),
    saved("b.md", 4, "02.5"),
    saved("a.md", 2, "03"),
    // The server leaves the fraction out when there is none.
    saved("c.md", 1, "02"),
    saved("b.md", 3, "01"),
  ];
  expect(newestOfEach(files).map(({ name, version }) => [name, version])).toEqual([
    ["c.md", 1],
    ["b.md", 4],
    ["a.md", 2],
  ]);
  expect(newestOfEach([])).toEqual([]);
});
