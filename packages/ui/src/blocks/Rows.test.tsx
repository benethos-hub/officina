import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { Entry, More, Row, Rows, Tile, Tiles } from "./Rows";

afterEach(cleanup);

test("a row is one link with its title, its state and its time", () => {
  const show = vi.fn();
  render(
    <Rows label="Threads">
      <Row
        href="#/threads/a"
        title="Weekend rates"
        about="4 runs, 2 in line"
        state={<span>asks</span>}
        when="10:12"
      />
      <Row href="#/threads/b" title="Monthly report" state={null} />
      <More show={show}>Show older threads</More>
    </Rows>,
  );
  const list = within(screen.getByRole("list", { name: "Threads" }));
  const [first, second] = list.getAllByRole("link");
  expect(first?.getAttribute("href")).toBe("#/threads/a");
  expect(first?.querySelector(".what")?.textContent).toBe("Weekend rates4 runs, 2 in line");
  expect(first?.querySelector(".mark")?.textContent).toBe("asks");
  expect(first?.querySelector(".when")?.textContent).toBe("10:12");
  // A row without a state keeps the place of one, so the times stand in a line.
  expect(second?.querySelector(".mark")?.textContent).toBe("");
  expect(second?.querySelector(".about")).toBeNull();
  fireEvent.click(list.getByRole("button", { name: "Show older threads" }));
  expect(show).toHaveBeenCalledOnce();
});

test("a plain list has rows without a state", () => {
  render(
    <Rows label="Chats" plain>
      <Row href="#/chats/a" title="A table file" when="today" />
    </Rows>,
  );
  expect(screen.getByRole("list", { name: "Chats" }).className).toBe("card lines plain");
  expect(screen.getByRole("link").querySelector(".mark")).toBeNull();
});

test("a tile is one link with the name, the state and what goes on", () => {
  render(
    <Tiles>
      <Tile
        href="#/projects/p"
        title="parking"
        state={<span>needs you</span>}
        about="Fees of a car park."
        foot="2 threads work"
      />
      <Tile href="#/projects/q" title="trial" quiet />
    </Tiles>,
  );
  const [tile, quiet] = screen.getAllByRole("link");
  if (tile === undefined) throw new Error("no tile");
  expect(tile.className).toBe("card tile");
  expect(quiet?.className).toBe("card tile quiet");
  expect(tile.getAttribute("href")).toBe("#/projects/p");
  expect(tile.parentElement?.className).toBe("tiles");
  expect(within(tile).getByRole("heading", { level: 3 }).textContent).toBe("parking");
  expect(tile.textContent).toBe("parkingneeds youFees of a car park.2 threads work");
});

test("an entry is a row with its tools and no link around it", () => {
  const remove = vi.fn();
  const { rerender } = render(
    <Rows label="Files" plain>
      <Entry
        title="fees.csv"
        about="saved by a person"
        when="2.3 kB"
        tools={
          <button type="button" onClick={remove}>
            Remove
          </button>
        }
      />
    </Rows>,
  );
  const [entry] = within(screen.getByRole("list", { name: "Files" })).getAllByRole(
    "listitem",
  );
  expect(entry?.querySelector(".what")?.textContent).toBe("fees.csvsaved by a person");
  expect(entry?.querySelector(".when")?.textContent).toBe("2.3 kB");
  expect(entry?.querySelector("a")).toBeNull();
  expect(entry?.querySelector(".below")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Remove" }));
  expect(remove).toHaveBeenCalledTimes(1);

  // What is open below it belongs to the same entry.
  rerender(
    <Rows label="Files" plain>
      <Entry title="fees.csv">
        <p>Remove it with all its versions?</p>
      </Entry>
    </Rows>,
  );
  const [open] = screen.getAllByRole("listitem");
  expect(open?.querySelector(".below")?.textContent).toBe(
    "Remove it with all its versions?",
  );
  expect(open?.querySelector(".when")).toBeNull();
  expect(open?.querySelector(".entrytools")).toBeNull();
});
