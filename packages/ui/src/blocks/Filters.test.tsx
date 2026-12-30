import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { Parts, PickFrom, Picks, SearchField, holds } from "./Filters";

afterEach(cleanup);

const STATES = [
  { value: "open", label: "Open", count: 4 },
  { value: "closed", label: "Closed", count: 26 },
] as const;

test("one of the choices is picked and a click picks another", () => {
  const pick = vi.fn();
  render(<Picks label="State" choices={[...STATES]} picked="open" pick={pick} />);
  const group = within(screen.getByRole("group", { name: "State" }));
  const [open, closed] = group.getAllByRole("button");
  expect(open?.textContent).toBe("Open 4");
  expect(open?.getAttribute("aria-pressed")).toBe("true");
  expect(closed?.getAttribute("aria-pressed")).toBe("false");
  expect(group.queryByText("State")).toBeNull();
  fireEvent.click(group.getByRole("button", { name: "Closed 26" }));
  expect(pick).toHaveBeenCalledWith("closed");
  fireEvent.click(group.getByRole("button", { name: "Open 4" }));
  expect(pick).toHaveBeenLastCalledWith("open");
});

test("a choice that may be let go is let go by a second click", () => {
  const pick = vi.fn();
  const letGo = vi.fn();
  const choices = [{ value: "2", label: "Only 2 engineer" }];
  const { rerender } = render(
    <Picks label="Agent" named choices={choices} picked={null} pick={pick} letGo={letGo} />,
  );
  expect(screen.getByText("Agent").tagName).toBe("SMALL");
  fireEvent.click(screen.getByRole("button", { name: "Only 2 engineer" }));
  expect(pick).toHaveBeenCalledWith("2");
  rerender(<Picks label="Agent" choices={choices} picked="2" pick={pick} letGo={letGo} />);
  fireEvent.click(screen.getByRole("button", { name: "Only 2 engineer" }));
  expect(letGo).toHaveBeenCalledOnce();
  expect(pick).toHaveBeenCalledOnce();
});

test("the parts of a page are links that say which one shows", () => {
  const parts = [
    { label: "Files", address: "#/a", count: 0 },
    { label: "Links", address: "#/a/links", count: 3 },
    { label: "Folders", address: "#/a/folders" },
  ];
  render(<Parts label="Attachments of parking" parts={parts} open="#/a/links" />);
  const bar = within(screen.getByRole("navigation", { name: "Attachments of parking" }));
  const links = bar.getAllByRole("link");
  expect(links.map((link) => [link.textContent, link.getAttribute("href")])).toEqual([
    ["Files 0", "#/a"],
    ["Links 3", "#/a/links"],
    // Nobody knows how many there are.
    ["Folders", "#/a/folders"],
  ]);
  expect(links.map((link) => link.getAttribute("aria-current"))).toEqual([null, "page", null]);
});

test("a filter with many choices stands in one field, with what each would show", () => {
  const pick = vi.fn();
  render(
    <PickFrom
      label="Kind"
      choices={[
        { value: "all", label: "All kinds" },
        { value: "fact", label: "Fact", count: 3 },
      ]}
      picked="all"
      pick={pick}
    />,
  );
  const field = screen.getByRole<HTMLSelectElement>("combobox", { name: "Kind" });
  expect([...field.options].map((option) => option.text)).toEqual(["All kinds", "Fact (3)"]);
  expect(field.value).toBe("all");
  fireEvent.change(field, { target: { value: "fact" } });
  expect(pick).toHaveBeenCalledExactlyOnceWith("fact");
});

test("the search field gives its words, and each of them is found without regard to case", () => {
  const change = vi.fn();
  render(<SearchField label="Find a thread" words="" change={change} />);
  const field = screen.getByRole<HTMLInputElement>("searchbox", { name: "Find a thread" });
  expect(field.placeholder).toBe("Find a thread");
  // The server refuses more than that.
  expect(field.maxLength).toBe(200);
  fireEvent.change(field, { target: { value: "Rates" } });
  expect(change).toHaveBeenCalledWith("Rates");
  expect(holds("Weekend rates", " Rates ")).toBe(true);
  expect(holds("Weekend rates", "")).toBe(true);
  expect(holds("Weekend rates", "report")).toBe(false);
  // Each word counts, wherever it stands.
  expect(holds("Rates-of-the-weekend.csv", "weekend  rates")).toBe(true);
  expect(holds("Rates-of-the-weekend.csv", "weekend report")).toBe(false);
});
