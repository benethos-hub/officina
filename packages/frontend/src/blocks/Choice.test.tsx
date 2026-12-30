import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import { HintedButton } from "./Button";
import { Choice, Choices } from "./Choice";

afterEach(cleanup);

test("two things stand side by side, each with the button that picks it", () => {
  const { container } = render(
    <Choices>
      <Choice
        title="In the memory now"
        button={<HintedButton hint="The new one is left out.">Keep this one</HintedButton>}
      >
        <p>Prices are kept in cents.</p>
      </Choice>
      <Choice title="New">
        <p>Prices are kept in euros.</p>
      </Choice>
    </Choices>,
  );
  expect(container.firstElementChild?.className).toBe("choices");
  const old = within(screen.getByRole("region", { name: "In the memory now" }));
  expect(old.getByRole("heading", { level: 4 }).textContent).toBe("In the memory now");
  expect(old.getByText("Prices are kept in cents.")).toBeTruthy();
  expect(old.getByRole("button", { name: "Keep this one" })).toBeTruthy();
  const added = within(screen.getByRole("region", { name: "New" }));
  expect(added.getByText("Prices are kept in euros.")).toBeTruthy();
  expect(added.queryByRole("button")).toBeNull();
});

test("a choice in a low place, without a title", () => {
  const { container } = render(
    <Choices tight>
      <Choice>Every price is a whole number.</Choice>
    </Choices>,
  );
  expect(container.firstElementChild?.className).toBe("choices tight");
  expect(screen.queryByRole("heading")).toBeNull();
  expect(screen.getByText("Every price is a whole number.")).toBeTruthy();
});
