import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import { StandalonePage } from "./StandalonePage";
import { useTabTitle } from "./tabTitle";

afterEach(cleanup);

function Shown({ lead }: { lead?: string }) {
  useTabTitle(() => 0);
  return (
    <StandalonePage icon="/icon.svg" name="Officina" title="Sign in" lead={lead}>
      <form aria-label="Sign in">fields</form>
    </StandalonePage>
  );
}

test("a page that stands alone is one card under the name of the product", () => {
  const { container } = render(<Shown lead="Your account was made by an administrator." />);
  const page = screen.getByRole("main");
  expect(page.className).toBe("standalone");
  const card = within(page).getByRole("region", { name: "Sign in" });
  expect(card.className).toBe("card");
  expect(within(card).getByRole("heading", { level: 1 }).textContent).toBe("Sign in");
  expect(card.querySelector(".product")?.textContent).toBe("Officina");
  // The sign says nothing that the name beside it does not say.
  expect(card.querySelector("img")?.getAttribute("alt")).toBe("");
  expect(card.querySelector(".lead")?.textContent).toBe(
    "Your account was made by an administrator.",
  );
  expect(within(card).getByRole("form", { name: "Sign in" }).textContent).toBe("fields");
  // No bar and no link to a page that needs a session.
  expect(container.querySelector("nav, a")).toBeNull();
});

test("such a page names itself in the tab and can do without a lead", () => {
  const { container } = render(<Shown />);
  expect(document.title).toBe("Sign in - Officina");
  expect(container.querySelector(".lead")).toBeNull();
});
