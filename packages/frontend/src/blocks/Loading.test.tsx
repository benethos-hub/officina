import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import { Loading } from "./Loading";

afterEach(cleanup);

const CANNOT = "This could not be loaded. Load the page again.";

test("a list that loads says so, and one that is there says nothing", () => {
  const { container, rerender } = render(<Loading unknown={false}>It is loading.</Loading>);
  expect(screen.getByText("It is loading.")).toBeDefined();
  expect(screen.queryByRole("alert")).toBeNull();
  rerender(<Loading unknown={false}>{null}</Loading>);
  expect(container.textContent).toBe("");
  rerender(<Loading unknown={false} />);
  expect(container.textContent).toBe("");
});

test("a list that cannot be loaded says so in place of its own sentence", () => {
  const { rerender } = render(<Loading unknown>It is loading.</Loading>);
  expect(screen.getByRole("alert").textContent).toBe(CANNOT);
  expect(screen.queryByText("It is loading.")).toBeNull();
  rerender(<Loading unknown />);
  expect(screen.getByRole("alert").textContent).toBe(CANNOT);
});
