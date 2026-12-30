import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import { Meter } from "./Meter";

afterEach(cleanup);

function measure(used: number, most: number, calm = false) {
  cleanup();
  render(
    <Meter label="Pinned" used={used} most={most} calm={calm}>
      {`${String(used)} of ${String(most)}`}
    </Meter>,
  );
  const bar = screen.getByRole("meter", { name: "Pinned" });
  const filled = bar.querySelector("span")?.style.width;
  return [bar.className, filled, bar.getAttribute("aria-valuenow")];
}

test("a bar shows how much of a limit is used", () => {
  expect(measure(1_000, 4_000)).toEqual(["meter", "25%", "1000"]);
  expect(screen.getByText("1000 of 4000")).toBeTruthy();
  expect(measure(3_200, 4_000)).toEqual(["meter near", "80%", "3200"]);
  expect(measure(4_000, 4_000)).toEqual(["meter full", "100%", "4000"]);
});

test("a calm bar keeps its colour up to its limit", () => {
  expect(measure(3_200, 4_000, true)).toEqual(["meter", "80%", "3200"]);
  expect(measure(4_600, 4_000, true)).toEqual(["meter", "100%", "4000"]);
});

test("a bar ends at its limit", () => {
  expect(measure(4_600, 4_000)).toEqual(["meter full", "100%", "4000"]);
  // Nothing at all is allowed.
  expect(measure(0, 0)).toEqual(["meter full", "100%", "0"]);
});
