import { cleanup, render } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import { titleOf, useTabName, useTabTitle } from "./tabTitle";

afterEach(cleanup);

const WAITING: Record<string, number> = { parking: 1 };

function Frame({ children }: { children?: React.ReactNode }) {
  useTabTitle((within) => (within === null ? 3 : (WAITING[within] ?? 0)));
  return children;
}

function Named({ name, within }: { name: string; within?: string }) {
  useTabName(name, within);
  return null;
}

test("the title names what waits first, then the page", () => {
  expect(titleOf("", 0)).toBe("agent-xt");
  expect(titleOf("", 2)).toBe("(2) agent-xt");
  expect(titleOf("parking", 0)).toBe("parking - agent-xt");
  expect(titleOf("parking", 1)).toBe("(1) parking - agent-xt");
});

test("a page names itself in the tab and counts what waits in its part", () => {
  const { rerender } = render(<Frame />);
  expect(document.title).toBe("(3) agent-xt");
  rerender(
    <Frame>
      <Named name="parking" within="parking" />
    </Frame>,
  );
  expect(document.title).toBe("(1) parking - agent-xt");
  rerender(
    <Frame>
      <Named name="trains" within="trains" />
    </Frame>,
  );
  expect(document.title).toBe("trains - agent-xt");
  rerender(<Frame />);
  expect(document.title).toBe("(3) agent-xt");
});
