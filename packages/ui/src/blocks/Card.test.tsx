import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import { Card, Fact, Facts, Written } from "./Card";

afterEach(cleanup);

test("a card has a title, its tools and names with what they stand for", () => {
  render(
    <>
      <Card title="Repository" tools={<button type="button">Change</button>}>
        <Facts>
          <Fact name="Name">parking</Fact>
          <Fact name="Branches">one for each thread</Fact>
        </Facts>
      </Card>
      <Card title="Archive" dashed>
        <p>Nothing is deleted.</p>
        <Written>{"Write English.\nTest first."}</Written>
      </Card>
    </>,
  );
  const card = screen.getByRole("region", { name: "Repository" });
  expect(card.className).toBe("card pad");
  expect(within(card).getByRole("heading", { level: 2 }).textContent).toBe("Repository");
  expect(within(card).getByRole("button", { name: "Change" })).toBeTruthy();
  const names = within(card).getAllByRole("term");
  expect(names.map((name) => name.textContent)).toEqual(["Name", "Branches"]);
  expect(within(card).getAllByRole("definition")[1]?.textContent).toBe(
    "one for each thread",
  );
  expect(screen.getByRole("region", { name: "Archive" }).className).toBe(
    "card pad dashed",
  );
  const written = screen.getByText(/Write English/);
  expect(written.className).toBe("written");
  expect(written.textContent).toBe("Write English.\nTest first.");
});
