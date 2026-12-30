import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { Dialog } from "./Dialog";

afterEach(cleanup);

function show(close = vi.fn(), onKey = vi.fn()) {
  render(
    <main>
      <button type="button">Open</button>
      <Dialog label="A plan" look="wide" close={close} onKey={onKey}>
        <a href="#/plan">Plan</a>
        <button type="button" disabled>
          Save
        </button>
        <button type="button">Close</button>
        <iframe title="The plan itself" />
      </Dialog>
    </main>,
  );
  const dialog = screen.getByRole("dialog", { name: "A plan" });
  const veil = dialog.parentElement;
  if (veil === null) throw new Error("there is nothing around the window");
  return { close, onKey, dialog, veil };
}

test("a window has the focus and stands above the whole page", () => {
  const { dialog } = show();
  expect(dialog.getAttribute("aria-modal")).toBe("true");
  expect(dialog.className).toBe("card dialog wide");
  expect(document.activeElement).toBe(dialog);
  // What cuts off the place where it was opened does not cut off the window.
  expect(dialog.closest("main")).toBeNull();
});

test("Escape and a click beside the window close it, a click in it does not", () => {
  const { close, onKey, dialog, veil } = show();
  fireEvent.mouseDown(within(dialog).getByRole("link"));
  expect(close).not.toHaveBeenCalled();
  fireEvent.mouseDown(veil);
  expect(close).toHaveBeenCalledTimes(1);
  fireEvent.keyDown(dialog, { key: "Escape" });
  expect(close).toHaveBeenCalledTimes(2);
  expect(onKey).not.toHaveBeenCalled();
  fireEvent.keyDown(dialog, { key: "ArrowDown" });
  expect(onKey).toHaveBeenCalledTimes(1);
  expect(close).toHaveBeenCalledTimes(2);
});

test("the focus stays in the window behind its last stop and before its first one", () => {
  const { dialog, veil } = show();
  const [before, behind] = veil.querySelectorAll<HTMLElement>(".edge");
  // The Tab key goes from stop to stop by itself. It would leave the window here.
  behind?.focus();
  expect(document.activeElement).toBe(within(dialog).getByRole("link"));
  before?.focus();
  expect(document.activeElement).toBe(within(dialog).getByTitle("The plan itself"));
});
