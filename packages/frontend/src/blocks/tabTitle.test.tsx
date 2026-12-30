import { cleanup, render } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import { titleOf, useTabName, useTabNameAbove, useTabTitle } from "./tabTitle";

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
  expect(titleOf("", 0)).toBe("Officina");
  expect(titleOf("", 2)).toBe("(2) Officina");
  expect(titleOf("parking", 0)).toBe("parking - Officina");
  expect(titleOf("parking", 1)).toBe("(1) parking - Officina");
});

test("a page names itself in the tab and counts what waits in its part", () => {
  const { rerender } = render(<Frame />);
  expect(document.title).toBe("(3) Officina");
  rerender(
    <Frame>
      <Named name="parking" within="parking" />
    </Frame>,
  );
  expect(document.title).toBe("(1) parking - Officina");
  rerender(
    <Frame>
      <Named name="trains" within="trains" />
    </Frame>,
  );
  expect(document.title).toBe("trains - Officina");
  rerender(<Frame />);
  expect(document.title).toBe("(3) Officina");
});

function Hiding() {
  useTabNameAbove("Your session ended");
  return null;
}

test("the tab says nothing of a page that something hides", () => {
  const parking = <Named name="parking" within="parking" />;
  const { rerender } = render(<Frame>{parking}</Frame>);
  rerender(
    <Frame>
      {parking}
      <Hiding />
    </Frame>,
  );
  expect(document.title).toBe("Your session ended - Officina");
  rerender(<Frame>{parking}</Frame>);
  expect(document.title).toBe("(1) parking - Officina");
});
