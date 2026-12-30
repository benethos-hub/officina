import { expect, test } from "vitest";

import { saySize, whyTooLarge } from "./size";

test("a size is said in the unit that fits it", () => {
  expect(saySize(0)).toBe("0 bytes");
  expect(saySize(1)).toBe("1 byte");
  expect(saySize(999)).toBe("999 bytes");
  expect(saySize(1_000)).toBe("1 kB");
  expect(saySize(2_340)).toBe("2.3 kB");
  expect(saySize(9_960)).toBe("10 kB");
  expect(saySize(48_600)).toBe("49 kB");
  expect(saySize(999_499)).toBe("999 kB");
  expect(saySize(999_500)).toBe("1 MB");
  expect(saySize(1_500_000)).toBe("1.5 MB");
  expect(saySize(20_000_000)).toBe("20 MB");
  expect(saySize(999_999_999)).toBe("1 GB");
  expect(saySize(1_000_000_000)).toBe("1 GB");
  expect(saySize(12_400_000_000)).toBe("12 GB");
});

test("a file at the limit is taken, and a larger one says how large it is", () => {
  expect(whyTooLarge(20_000_000)).toBeNull();
  expect(whyTooLarge(31_200_000)).toBe("The file has 31 MB. A file has at most 20 MB.");
});
