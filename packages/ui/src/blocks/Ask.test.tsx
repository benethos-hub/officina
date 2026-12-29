import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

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
