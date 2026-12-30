import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import { Unfold, Unfolds } from "./Unfold";

afterEach(cleanup);

test("a row shows its parts in one line and the rest below it", () => {
  render(
    <Unfolds label="Entries">
      <Unfold name="Decision" text="Count in euros." about="By a person" mark="pinned">
        <p>Dollars were asked for once.</p>
      </Unfold>
      <Unfold text="A row without a name" open>
        <p>It is open.</p>
      </Unfold>
    </Unfolds>,
  );
  expect(screen.getByRole("list", { name: "Entries" }).className).toBe("card unfolds");
  const [closed, open] = screen.getAllByRole<HTMLDetailsElement>("group");
  expect(closed?.open).toBe(false);
  expect(closed?.className).toBe("unfold");
  const line = closed?.querySelector("summary");
  expect(line?.querySelector(".name")?.textContent).toBe("Decision");
  expect(line?.querySelector(".text")?.textContent).toBe("Count in euros.By a person");
  expect(line?.querySelector(".mark")?.textContent).toBe("pinned");
  expect(closed?.querySelector(".unfolded")?.textContent).toBe(
    "Dollars were asked for once.",
  );
  expect(open?.open).toBe(true);
  expect(open?.className).toBe("unfold nameless");
  expect(open?.querySelector("summary")?.textContent).toBe("A row without a name");
});

test("a list beside a history is no card", () => {
  render(
    <Unfolds label="Points" tight>
      <Unfold text="A point">more</Unfold>
    </Unfolds>,
  );
  expect(screen.getByRole("list", { name: "Points" }).className).toBe("unfolds tight");
});
