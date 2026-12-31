import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { Guard } from "./Guard";

// React writes an error that a guard caught to the console all the same.
beforeEach(() => {
  vi.spyOn(console, "error").mockImplementation(() => undefined);
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function Part({ fails }: { fails: boolean }) {
  if (fails) throw new Error("This part fails.");
  return <p>The part</p>;
}

function Around({ fails, about = "one" }: { fails: boolean; about?: string }) {
  return (
    <>
      <p>The rest of the page</p>
      <Guard key={about} instead={<p>The part could not be shown</p>}>
        <Part fails={fails} />
      </Guard>
    </>
  );
}

test("a part that fails leaves the rest of the page", () => {
  const { rerender } = render(<Around fails={false} />);
  expect(screen.getByText("The part")).toBeTruthy();
  expect(screen.queryByText("The part could not be shown")).toBeNull();
  rerender(<Around fails />);
  expect(screen.queryByText("The part")).toBeNull();
  expect(screen.getByText("The part could not be shown")).toBeTruthy();
  expect(screen.getByText("The rest of the page")).toBeTruthy();
});

test("a guard with another key tries again", () => {
  const { rerender } = render(<Around fails />);
  rerender(<Around fails={false} />);
  expect(screen.queryByText("The part")).toBeNull();
  rerender(<Around fails={false} about="two" />);
  expect(screen.getByText("The part")).toBeTruthy();
});
