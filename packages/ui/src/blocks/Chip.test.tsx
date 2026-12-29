import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import { Chip, Count } from "./Chip";

afterEach(cleanup);

test("a chip carries its look and is no button", () => {
  render(<Chip look="wait">asks</Chip>);
  const chip = screen.getByText("asks");
  expect(chip.className).toBe("chip wait");
  expect(chip.tagName).toBe("SPAN");
  expect(screen.queryByRole("button")).toBeNull();
});

test("a count says how many there are, in a colour when it is told one", () => {
  render(
    <>
      <Count of={4} />
      <Count of={2} look="wait" />
    </>,
  );
  expect(screen.getByText("4").className).toBe("count");
  expect(screen.getByText("2").className).toBe("count wait");
});
