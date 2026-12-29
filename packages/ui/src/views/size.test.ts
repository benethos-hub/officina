import { expect, test } from "vitest";

import { saySize } from "./size";

test("a size is said in the unit that fits it", () => {
  expect(saySize(0)).toBe("0 bytes");
  expect(saySize(1)).toBe("1 byte");
  expect(saySize(999)).toBe("999 bytes");
  expect(saySize(1_000)).toBe("1.0 kB");
  expect(saySize(2_340)).toBe("2.3 kB");
  expect(saySize(48_600)).toBe("49 kB");
  expect(saySize(1_500_000)).toBe("1.5 MB");
  expect(saySize(20_000_000)).toBe("20 MB");
  expect(saySize(1_000_000_000)).toBe("1000 MB");
});
