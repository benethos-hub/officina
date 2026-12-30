import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { Ask } from "./Ask";

afterEach(cleanup);

test("the card names the way to what asks and since when", () => {
  const way = [
    { label: "parking", address: "#/projects/p" },
    { label: "Count cars", address: "#/threads/t" },
    { label: "Run 2", address: "#/runs/r" },
  ];
  render(
    <Ask label="A command of 2 engineer" way={way} since="2 engineer asks, since 10:19">
      <p>May the agent run this command?</p>
    </Ask>,
  );
  const card = within(screen.getByRole("article", { name: "A command of 2 engineer" }));
  const links = card.getAllByRole("link").map((link) => link.getAttribute("href"));
  expect(links).toEqual(["#/projects/p", "#/threads/t", "#/runs/r"]);
  expect(card.getByText("parking").parentElement?.textContent).toBe(
    "parking / Count cars / Run 2",
  );
  expect(card.getByText("2 engineer asks, since 10:19").className).toBe("since");
  expect(card.getByText("May the agent run this command?")).toBeTruthy();
});

test("on the page of what asks the card has no way", () => {
  const { container } = render(
    <Ask label="A question">
      <p>A comma or a tab?</p>
    </Ask>,
  );
  expect(screen.queryByRole("link")).toBeNull();
  expect(container.querySelector(".from")).toBeNull();
});

test("a card that a person opened has the focus, and Escape puts it away", () => {
  const button = render(<button type="button">Close the thread</button>).getByRole("button");
  button.focus();
  const putAway = vi.fn();
  const { unmount } = render(
    <Ask label="Close the thread" putAway={putAway}>
      <button type="button">Take the result</button>
    </Ask>,
  );
  const card = screen.getByRole("article", { name: "Close the thread" });
  expect(document.activeElement).toBe(card);
  fireEvent.keyDown(screen.getByRole("button", { name: "Take the result" }), {
    key: "Escape",
  });
  expect(putAway).toHaveBeenCalledOnce();
  unmount();
  expect(document.activeElement).toBe(button);
});

test("a card that comes by itself leaves the focus where it is", () => {
  render(
    <Ask label="A question">
      <input aria-label="Answer" />
    </Ask>,
  );
  expect(document.activeElement).toBe(document.body);
  fireEvent.keyDown(screen.getByLabelText("Answer"), { key: "Escape" });
  expect(screen.getByRole("article").getAttribute("tabindex")).toBeNull();
});
