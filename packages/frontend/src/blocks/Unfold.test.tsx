import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { Unfold, Unfolds } from "./Unfold";

afterEach(cleanup);

test("a row shows its parts in one line and the rest below it", () => {
  render(
    <Unfolds label="Entries">
      <Unfold
        name="Decision"
        text="Count in euros."
        about="By a person"
        from="Since Monday"
        mark="pinned"
      >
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
  expect(line?.querySelector(".text")?.textContent).toBe(
    "Count in euros.By a personSince Monday",
  );
  expect(line?.querySelector(".words")?.textContent).toBe("Count in euros.");
  expect(line?.querySelector(".mark")?.textContent).toBe("pinned");
  expect(closed?.querySelector(".unfolded")?.textContent).toBe(
    "Dollars were asked for once.",
  );
  expect(open?.open).toBe(true);
  expect(open?.className).toBe("unfold nameless");
  expect(open?.querySelector("summary")?.textContent).toBe("A row without a name");
});

test("a row on demand makes its parts when it opens, and keeps them", () => {
  const made = vi.fn();
  function Parts({ of }: { of: string }) {
    made(of);
    return <p>What {of} is made of.</p>;
  }
  render(
    <Unfolds label="Entries">
      <Unfold text="closed" onDemand>
        <Parts of="the closed one" />
      </Unfold>
      <Unfold text="open" onDemand open>
        <Parts of="the open one" />
      </Unfold>
      <Unfold text="led" onDemand led>
        <Parts of="the one of a link" />
      </Unfold>
    </Unfolds>,
  );
  const [row] = screen.getAllByRole<HTMLDetailsElement>("group");
  expect(made.mock.calls).toEqual([["the open one"], ["the one of a link"]]);
  expect(row?.querySelector(".unfolded")).toBeNull();
  function turn(open: boolean) {
    if (row === undefined) throw new Error("no row");
    row.open = open;
    fireEvent(row, new Event("toggle"));
  }
  turn(true);
  expect(row?.querySelector(".unfolded")?.textContent).toBe("What the closed one is made of.");
  turn(false);
  expect(row?.querySelector(".unfolded")).not.toBeNull();
});

test("a row that a link led to is open and has the focus", () => {
  function List({ led }: { led: string }) {
    return (
      <Unfolds label="Points">
        {["one", "two"].map((name) => (
          <Unfold key={name} text={name} led={name === led}>
            more
          </Unfold>
        ))}
      </Unfolds>
    );
  }
  const scroll = vi.spyOn(Element.prototype, "scrollIntoView");
  const { rerender } = render(<List led="two" />);
  const rows = screen.getAllByRole<HTMLDetailsElement>("group");
  const isOpen = () => rows.map((row) => row.open);
  expect(isOpen()).toEqual([false, true]);
  expect(document.activeElement?.textContent).toBe("two");
  // The whole row comes into sight, with what opened below its line.
  expect(scroll.mock.contexts).toEqual([rows[1]]);
  rerender(<List led="one" />);
  expect(isOpen()).toEqual([true, false]);
  expect(document.activeElement?.textContent).toBe("one");
});

test("a list beside a history is no card, and one that is searched is not cut", () => {
  render(
    <>
      <Unfolds label="Points" tight>
        <Unfold text="A point">more</Unfold>
      </Unfolds>
      <Unfolds label="Found" whole>
        <Unfold text="A long point">more</Unfold>
      </Unfolds>
    </>,
  );
  const look = (name: string) => screen.getByRole("list", { name }).className;
  expect(look("Points")).toBe("unfolds tight");
  expect(look("Found")).toBe("card unfolds whole");
});
