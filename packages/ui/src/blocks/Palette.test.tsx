import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { StrictMode } from "react";
import { afterEach, expect, test, vi } from "vitest";

import { Hit, HitGroup, Hits, Palette, PaletteField } from "./Palette";

afterEach(() => {
  cleanup();
  window.location.hash = "";
});

function show(close = vi.fn(), pick = vi.fn()) {
  render(
    <>
      <button type="button">Search</button>
      <Palette label="Search" close={close}>
        <PaletteField label="Search" placeholder="Find a thread" words="rate" change={vi.fn()} />
        <Hits>
          <HitGroup title="Threads" below="More fit.">
            <Hit
              href="#/threads/a"
              icon="threads"
              title="Weekend rates"
              about="Rates for Saturday"
              beside={<small>parking</small>}
              pick={pick}
            />
            <Hit href="#/threads/b" icon="threads" title="Day rates" pick={pick} />
          </HitGroup>
        </Hits>
      </Palette>
    </>,
  );
  return { close, pick, dialog: screen.getByRole("dialog", { name: "Search" }) };
}

test("the window shows its field and its hits in groups", () => {
  const { dialog } = show();
  expect(dialog.getAttribute("aria-modal")).toBe("true");
  const field = within(dialog).getByRole<HTMLInputElement>("searchbox", { name: "Search" });
  expect(field.value).toBe("rate");
  // A person writes at once.
  expect(document.activeElement).toBe(field);
  const group = within(within(dialog).getByRole("region", { name: "Threads" }));
  expect(group.getByRole("heading", { level: 3 }).textContent).toBe("Threads");
  const [first, second] = group.getAllByRole("link");
  expect(first?.getAttribute("href")).toBe("#/threads/a");
  expect(first?.textContent).toBe("Weekend ratesRates for Saturdayparking");
  expect(second?.textContent).toBe("Day rates");
  expect(group.getByText("More fit.").className).toBe("hint");
});

test("Escape and a click beside the window close it, a click in it does not", () => {
  const { close, dialog } = show();
  fireEvent.mouseDown(dialog);
  expect(close).not.toHaveBeenCalled();
  fireEvent.mouseDown(dialog.parentElement ?? dialog);
  expect(close).toHaveBeenCalledTimes(1);
  fireEvent.keyDown(within(dialog).getByRole("searchbox"), { key: "Escape" });
  expect(close).toHaveBeenCalledTimes(2);
});

test("the arrow keys go through the field and the hits", () => {
  const { dialog } = show();
  const field = within(dialog).getByRole("searchbox");
  const [first, second] = within(dialog).getAllByRole("link");
  const press = (key: string) => fireEvent.keyDown(document.activeElement ?? field, { key });
  press("ArrowDown");
  expect(document.activeElement).toBe(first);
  press("ArrowDown");
  expect(document.activeElement).toBe(second);
  // There is nothing behind the last hit.
  press("ArrowDown");
  expect(document.activeElement).toBe(second);
  press("ArrowUp");
  press("ArrowUp");
  expect(document.activeElement).toBe(field);
});

test("the Tab key stays in the window", () => {
  const { dialog } = show();
  const field = within(dialog).getByRole("searchbox");
  const [first, last] = within(dialog).getAllByRole("link");
  const tab = (shiftKey = false) =>
    fireEvent.keyDown(document.activeElement ?? field, { key: "Tab", shiftKey });
  expect(tab(true)).toBe(false);
  expect(document.activeElement).toBe(last);
  expect(tab()).toBe(false);
  expect(document.activeElement).toBe(field);
  // Between two stops the browser moves the focus.
  expect(tab()).toBe(true);
  first?.focus();
  expect(tab()).toBe(true);
  expect(tab(true)).toBe(true);
  // A click between the hits gives the focus to the window itself.
  dialog.focus();
  expect(tab(true)).toBe(false);
  expect(document.activeElement).toBe(last);
});

test("Enter in the field opens the first hit", () => {
  const { pick, dialog } = show();
  const field = within(dialog).getByRole("searchbox");
  fireEvent.keyDown(field, { key: "Enter" });
  expect(pick).toHaveBeenCalledTimes(1);
  // Enter on a hit is the click of the browser. The window does nothing more.
  const [first] = within(dialog).getAllByRole("link");
  if (first === undefined) throw new Error("no hit");
  fireEvent.keyDown(first, { key: "Enter" });
  expect(pick).toHaveBeenCalledTimes(1);
});

test("the focus goes back to where it was when the window closes", () => {
  const opener = render(<button type="button">Open</button>);
  const button = opener.getByRole("button", { name: "Open" });
  button.focus();
  const { unmount } = render(
    <Palette label="Search" close={vi.fn()}>
      <PaletteField label="Search" placeholder="" words="" change={vi.fn()} />
    </Palette>,
  );
  expect(document.activeElement).not.toBe(button);
  unmount();
  expect(document.activeElement).toBe(button);
});

test("the field has the focus while someone works at the code, too", () => {
  const button = render(<button type="button">Open</button>).getByRole("button");
  button.focus();
  // React runs each effect twice then, with its end in between.
  const { unmount } = render(
    <StrictMode>
      <Palette label="Search" close={vi.fn()}>
        <PaletteField label="Search" placeholder="" words="" change={vi.fn()} />
      </Palette>
    </StrictMode>,
  );
  expect(document.activeElement).toBe(screen.getByRole("searchbox"));
  unmount();
  expect(document.activeElement).toBe(button);
});
