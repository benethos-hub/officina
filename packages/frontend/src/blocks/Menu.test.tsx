import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { Menu, MenuItem, MenuLine } from "./Menu";

afterEach(cleanup);

const act = vi.fn();

afterEach(() => {
  act.mockClear();
});

function show(upwards = false) {
  render(
    <>
      <Menu label="Change the project" button="parking" upwards={upwards}>
        <input aria-label="Find a project" />
        <MenuItem href="#/projects/p" current mark={<span className="dot wait" />}>
          parking
        </MenuItem>
        <MenuItem href="#/projects/t">trains</MenuItem>
        <MenuLine />
        <MenuItem icon="colours" act={act}>
          Dark
        </MenuItem>
        <MenuItem icon="out" later="not available yet">
          Sign out
        </MenuItem>
      </Menu>
      <p>elsewhere</p>
    </>,
  );
  return screen.getByTitle<HTMLButtonElement>("Change the project");
}

function list() {
  return screen.queryByRole("group", { name: "Change the project" });
}

/** Put the button at a place of the window. Width and height follow. */
function put(button: HTMLElement, at: { left: number; top: number; right: number; bottom: number }) {
  const rect = { ...at, x: at.left, y: at.top, width: at.right - at.left, height: at.bottom - at.top };
  vi.spyOn(button, "getBoundingClientRect").mockReturnValue({ ...rect, toJSON: () => rect });
}

test("the button opens the list and a second click closes it", () => {
  const button = show();
  expect(list()).toBeNull();
  expect(button.getAttribute("aria-expanded")).toBe("false");
  fireEvent.click(button);
  expect(button.getAttribute("aria-expanded")).toBe("true");
  const entries = within(list() ?? document.body);
  expect(entries.getByRole("link", { name: "parking" }).getAttribute("aria-current")).toBe(
    "true",
  );
  expect(entries.getByRole("link", { name: "trains" }).getAttribute("aria-current")).toBeNull();
  fireEvent.click(button);
  expect(list()).toBeNull();
});

test("the list closes on a click elsewhere and on Escape, and stays for its field", () => {
  const button = show();
  fireEvent.click(button);
  fireEvent.mouseDown(screen.getByLabelText("Find a project"));
  fireEvent.click(screen.getByLabelText("Find a project"));
  expect(list()).not.toBeNull();
  fireEvent.mouseDown(screen.getByText("elsewhere"));
  expect(list()).toBeNull();
  fireEvent.click(button);
  fireEvent.keyDown(document, { key: "Escape" });
  expect(list()).toBeNull();
  expect(document.activeElement).toBe(button);
});

test("the list closes when the focus goes on to something behind it", () => {
  const button = show();
  fireEvent.click(button);
  const field = screen.getByLabelText("Find a project");
  fireEvent.focusOut(button, { relatedTarget: field });
  // Some browsers name nothing when a person clicks on a button.
  fireEvent.focusOut(field, { relatedTarget: null });
  expect(list()).not.toBeNull();
  fireEvent.focusOut(field, { relatedTarget: screen.getByText("elsewhere") });
  expect(list()).toBeNull();
});

test("a click on an entry does what the entry is for and closes the list", () => {
  const button = show();
  fireEvent.click(button);
  fireEvent.click(screen.getByRole("button", { name: "Dark" }));
  expect(act).toHaveBeenCalledOnce();
  expect(list()).toBeNull();
  expect(document.activeElement).toBe(button);
  fireEvent.click(button);
  const later = screen.getByRole<HTMLButtonElement>("button", { name: /Sign out/ });
  expect(later.disabled).toBe(true);
  expect(later.textContent).toBe("Sign outnot available yet");
});

test("the list takes its place from the window, below a wide button", () => {
  const button = show();
  put(button, { left: 10, top: 100, right: 250, bottom: 140 });
  fireEvent.click(button);
  const { style } = list() ?? document.body;
  expect([style.left, style.top, style.width]).toEqual(["10px", "144px", "240px"]);
  expect(style.maxHeight).toBe(`${String(window.innerHeight - 144 - 12)}px`);
});

test("beside a narrow button, and upwards at the foot of the bar", () => {
  const button = show(true);
  put(button, { left: 8, top: 700, right: 52, bottom: 740 });
  fireEvent.click(button);
  const narrow = (list() ?? document.body).style;
  expect([narrow.left, narrow.width]).toEqual(["60px", "250px"]);
  expect(narrow.bottom).toBe(`${String(window.innerHeight - 740)}px`);
  expect(narrow.top).toBe("");
  fireEvent.click(button);
  put(button, { left: 10, top: 700, right: 250, bottom: 740 });
  fireEvent.click(button);
  const wide = (list() ?? document.body).style;
  expect([wide.left, wide.width]).toEqual(["10px", "240px"]);
  expect(wide.bottom).toBe(`${String(window.innerHeight - 696)}px`);
});
