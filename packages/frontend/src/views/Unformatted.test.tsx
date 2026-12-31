import { cleanup, render } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { Formatted } from "./Formatted";

// The library fails at a text that is nested in a way nobody thought of.
vi.mock("react-markdown", () => ({
  default: ({ children }: { children: string }) => {
    if (children.includes("nested")) throw new RangeError("Too much recursion");
    return <p>{children}</p>;
  },
}));

afterEach(cleanup);

test("a text that the library cannot take stands there as it is", () => {
  const said = vi.spyOn(console, "error").mockImplementation(() => undefined);
  const { container, rerender } = render(<Formatted text="*nested* words" />);
  expect(container.querySelector(".formatted > pre")?.textContent).toBe("*nested* words");
  // The next text is tried again.
  rerender(<Formatted text="other words" />);
  expect(container.querySelector("pre")).toBeNull();
  expect(container.querySelector("p")?.textContent).toBe("other words");
  said.mockRestore();
});
