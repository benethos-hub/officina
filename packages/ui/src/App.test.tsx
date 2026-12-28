import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";

import { App } from "./App";

test("the page shows the name of the system", () => {
  render(<App />);
  expect(screen.getByRole("heading", { name: "agent-xt" })).toBeDefined();
});
