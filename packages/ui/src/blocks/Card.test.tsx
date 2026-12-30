import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { Card, Fact, Facts, Written } from "./Card";

afterEach(cleanup);

test("a card has a title, its tools and names with what they stand for", () => {
  render(
    <>
      <Card title="Repository" tools={<button type="button">Change</button>}>
        <Facts>
          <Fact name="Name">parking</Fact>
          <Fact name="Branches">one for each thread</Fact>
          <Fact name="Newest branch" wide>
            agent-xt/parking/weekend-rates
          </Fact>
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
  expect(names.map((name) => name.textContent)).toEqual([
    "Name",
    "Branches",
    "Newest branch",
  ]);
  expect(within(card).getAllByRole("definition")[1]?.textContent).toBe(
    "one for each thread",
  );
  // A long value stands below its name, over the whole width.
  const wide = within(card).getByText("agent-xt/parking/weekend-rates");
  expect(wide.className).toBe("wide");
  expect(names.map((name) => name.className)).toEqual(["", "", "wide"]);
  expect(screen.getByRole("region", { name: "Archive" }).className).toBe(
    "card pad dashed",
  );
  const written = screen.getByText(/Write English/);
  expect(written.className).toBe("written");
  expect(written.textContent).toBe("Write English.\nTest first.");
});

test("a card that a link leads to is in sight and has the focus", () => {
  const scroll = vi.spyOn(Element.prototype, "scrollIntoView");
  const { rerender } = render(<Card title="Memory">Kept.</Card>);
  const card = screen.getByRole("region", { name: "Memory" });
  expect(scroll).not.toHaveBeenCalled();
  expect(card.hasAttribute("tabindex")).toBe(false);
  rerender(
    <Card title="Memory" led>
      Kept.
    </Card>,
  );
  expect(scroll.mock.contexts).toEqual([card]);
  expect(document.activeElement).toBe(card);
  scroll.mockRestore();
});
