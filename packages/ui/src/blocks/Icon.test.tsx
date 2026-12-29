import { cleanup, render } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import { Icon } from "./Icon";

afterEach(cleanup);

test("an icon is a drawing that a screen reader passes by", () => {
  const { container } = render(<Icon name="settings" />);
  const drawing = container.querySelector("svg");
  expect(drawing?.getAttribute("aria-hidden")).toBe("true");
  expect(drawing?.dataset.icon).toBe("settings");
  expect(drawing?.querySelectorAll("circle")).toHaveLength(2);
});
