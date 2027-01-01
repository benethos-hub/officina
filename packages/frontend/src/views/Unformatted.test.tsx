import { cleanup, render } from "@testing-library/react";
import { toJsxRuntime } from "hast-util-to-jsx-runtime";
import type { ReactNode } from "react";
import { afterEach, expect, test, vi } from "vitest";

import { Formatted } from "./Formatted";

// The page cannot show a text that is nested in a way nobody thought of.
vi.mock("hast-util-to-jsx-runtime", async (original) => {
  const real = await original<typeof import("hast-util-to-jsx-runtime")>();
  const show = (...given: Parameters<typeof real.toJsxRuntime>) => {
    if (JSON.stringify(given[0]).includes("nested")) throw new RangeError("Too much recursion");
    return real.toJsxRuntime(...given) as ReactNode;
  };
  return { toJsxRuntime: vi.fn(show) };
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

test("a text that the page cannot show stands there as it is", () => {
  vi.spyOn(console, "error").mockImplementation(() => undefined);
  const { container, rerender } = render(<Formatted text="*nested* words" />);
  expect(container.querySelector(".formatted > pre")?.textContent).toBe("*nested* words");
  // The next text is tried again.
  rerender(<Formatted text="other words" />);
  expect(container.querySelector("pre")).toBeNull();
  expect(container.querySelector("p")?.textContent).toBe("other words");
});

test("a text that stays is not formatted again with the page around it", () => {
  const { rerender } = render(<Formatted text="Some *words*" />);
  const times = vi.mocked(toJsxRuntime).mock.calls.length;
  rerender(<Formatted text="Some *words*" />);
  expect(vi.mocked(toJsxRuntime).mock.calls).toHaveLength(times);
});
