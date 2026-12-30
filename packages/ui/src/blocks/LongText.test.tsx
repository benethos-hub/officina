import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import { LongText } from "./LongText";

afterEach(cleanup);

const lines = (count: number) =>
  Array.from({ length: count }, (_, at) => `line ${String(at + 1)}`).join("\n");

test("a short text stands whole and has nothing to open", () => {
  const { container } = render(<LongText text={lines(10)} whole="The whole task" />);
  expect(container.innerHTML).toBe(lines(10));
});

test("a long text shows its first lines and opens as a whole", () => {
  const { container } = render(<LongText text={`\n${lines(11)}\n`} whole="The whole task" />);
  // The style sheet cuts it after five of them.
  expect(container.querySelector(".first")?.textContent).toBe(lines(6));
  const part = screen.getByRole<HTMLDetailsElement>("group");
  expect(part.open).toBe(false);
  expect(part.querySelector("summary")?.textContent).toBe("The whole task");
  expect(part.querySelector(".folded")?.textContent).toBe(lines(11));
});

test("a single line can be long too", () => {
  const { rerender } = render(<LongText text={"a".repeat(800)} whole="The whole task" />);
  expect(screen.queryByRole("group")).toBeNull();
  rerender(<LongText text={"a".repeat(801)} whole="The whole task" />);
  expect(screen.getByRole("group")).toBeTruthy();
});
