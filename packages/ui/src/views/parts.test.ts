import { expect, test } from "vitest";

import { inParts } from "./parts";

function at(...positions: number[]) {
  return positions.map((position) => ({ position }));
}

test("a long list is split by the positions of its events", () => {
  expect(inParts([])).toEqual([]);
  expect(inParts(at(3, 499, 500, 1700))).toEqual([
    [0, at(3, 499)],
    [1, at(500)],
    [3, at(1700)],
  ]);
});

test("an event stays in its part when others are taken away", () => {
  expect(inParts(at(499, 501, 1700)).map(([part]) => part)).toEqual([0, 1, 3]);
});
