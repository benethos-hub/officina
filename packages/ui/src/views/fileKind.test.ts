import { expect, test } from "vitest";

import { sayKind } from "./fileKind";

test("the kind of a file is said in words", () => {
  expect(sayKind("text/csv")).toBe("CSV table");
  expect(
    sayKind("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
  ).toBe("Excel table");
  // A later server can know more kinds.
  expect(sayKind("audio/ogg")).toBe("audio/ogg");
  // The ending in the name says more than this kind does.
  expect(sayKind("application/octet-stream")).toBeNull();
});
