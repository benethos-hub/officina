import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import { Fold } from "./Fold";

afterEach(cleanup);

test("a part that folds is closed until it is told otherwise", () => {
  const { rerender } = render(<Fold summary="Result">7 passed</Fold>);
  const part = screen.getByRole<HTMLDetailsElement>("group");
  expect(part.open).toBe(false);
  expect(part.querySelector("summary")?.textContent).toBe("Result");
  expect(screen.getByText("7 passed").className).toBe("folded");
  rerender(
    <Fold summary="Result" open>
      7 passed
    </Fold>,
  );
  expect(part.open).toBe(true);
});

test("what has to be loaded is made when the part opens for the first time", () => {
  render(
    <Fold summary="Result" onDemand>
      7 passed
    </Fold>,
  );
  expect(screen.queryByText("7 passed")).toBeNull();
  const part = screen.getByRole<HTMLDetailsElement>("group");
  const turn = (open: boolean) => {
    part.open = open;
    fireEvent(part, new Event("toggle"));
  };
  turn(true);
  expect(screen.getByText("7 passed")).toBeTruthy();
  // It is not made anew the next time.
  turn(false);
  expect(screen.getByText("7 passed")).toBeTruthy();
});
