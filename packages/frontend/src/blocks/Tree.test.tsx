import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { Tree, TreeFile, TreeFolder, TreeNote } from "./Tree";

afterEach(cleanup);

test("a folder is closed at first, and what is in it is made when it opens", () => {
  const made = vi.fn<() => void>();
  function Inside() {
    made();
    return <TreeFile name="app.py" />;
  }
  render(
    <Tree label="Files">
      <TreeFolder name="src">
        <Inside />
      </TreeFolder>
    </Tree>,
  );
  const folder = screen.getByRole("button", { name: "src" });
  expect(folder.getAttribute("aria-expanded")).toBe("false");
  expect(made).not.toHaveBeenCalled();

  fireEvent.click(folder);
  expect(folder.getAttribute("aria-expanded")).toBe("true");
  const inside = screen.getByRole("list", { name: "src" });
  expect(inside.id).toBe(folder.getAttribute("aria-controls"));
  expect(within(inside).getByText("app.py")).toBeTruthy();

  // What was made stays, so a folder that opens again asks for nothing.
  fireEvent.click(folder);
  expect(folder.getAttribute("aria-expanded")).toBe("false");
  expect(screen.getByText("app.py").closest("ul")?.hidden).toBe(true);
  fireEvent.click(folder);
  expect(screen.getByText("app.py").closest("ul")?.hidden).toBe(false);
});

test("a file has its sign, a few words and its tools, and a note stands among them", () => {
  render(
    <Tree label="Files">
      <TreeFile
        sign={<i>MD</i>}
        name="README.md"
        about="2 kB"
        tools={<button type="button">Preview</button>}
      >
        <dialog aria-label="Preview of README.md" />
      </TreeFile>
      <TreeNote>and 3 more</TreeNote>
    </Tree>,
  );
  const rows = within(screen.getByRole("list", { name: "Files" })).getAllByRole("listitem");
  expect(rows.map((row) => row.textContent)).toEqual(["MDREADME.md2 kBPreview", "and 3 more"]);
  expect(within(rows[0] as HTMLElement).getByRole("button", { name: "Preview" })).toBeTruthy();
});
