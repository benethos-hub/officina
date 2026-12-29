import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import { Chip } from "./Chip";

afterEach(cleanup);

test("a chip carries its look and is no button", () => {
  render(<Chip look="wait">asks</Chip>);
  const chip = screen.getByText("asks");
  expect(chip.className).toBe("chip wait");
  expect(chip.tagName).toBe("SPAN");
  expect(screen.queryByRole("button")).toBeNull();
});
