import { cleanup, render, screen } from "@testing-library/react";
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
