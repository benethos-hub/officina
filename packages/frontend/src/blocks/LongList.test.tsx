import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { LongList, useSoFar } from "./LongList";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

interface ListProps {
  /** Null as long as the page has none of them. */
  all: number | null;
  filter?: string;
  /** The page has all rows itself. Otherwise the server gives as many as are asked for. */
  whole?: boolean;
}

/** A list of so many rows, of which each filter finds some. */
function List({ all, filter = "", whole = false }: ListProps) {
  const soFar = useSoFar(whole ? { filter, all } : { filter });
  const shown = Math.min(all ?? 0, soFar.most);
  return (
    <LongList soFar={soFar} shown={shown} of={all ?? 0}>
      <RowsUpTo count={shown} />
    </LongList>
  );
}

function RowsUpTo({ count }: { count: number }) {
  return (
    <ul>
      {Array.from({ length: count }, (_, place) => (
        <li key={place}>
          <a href={`#/${String(place + 1)}`}>row {place + 1}</a>
        </li>
      ))}
    </ul>
  );
}

const rows = () => screen.queryAllByRole("listitem").length;
const more = () => screen.queryByRole("button", { name: "Show more" });
/** The line with the button. */
const line = () => more()?.parentElement?.textContent;

function press() {
  const button = more();
  if (button === null) throw new Error("no button");
  button.focus();
  fireEvent.click(button);
}

test("a long list says how much of it stands there and brings 20 more with each step", () => {
  const { container } = render(<List all={57} />);
  expect(rows()).toBe(20);
  expect(line()).toBe("20 of 57Show more");
  // The line stands at the end of the list.
  expect(container.lastElementChild).toBe(more()?.parentElement);
  press();
  expect([rows(), line()]).toEqual([40, "40 of 57Show more"]);
  press();
  expect([rows(), more()]).toEqual([57, null]);
});

test("a list that stands there whole has no such line", () => {
  const { rerender } = render(<List all={20} />);
  expect(more()).toBeNull();
  rerender(<List all={0} />);
  expect(more()).toBeNull();
  rerender(<List all={1_234} />);
  expect(line()).toBe(`20 of ${(1_234).toLocaleString()}Show more`);
});

test("what a person asked for stays with something new, and another filter begins anew", () => {
  const { rerender } = render(<List all={57} />);
  press();
  rerender(<List all={58} />);
  expect(line()).toBe("40 of 58Show more");
  rerender(<List all={45} filter="fees" />);
  expect(line()).toBe("20 of 45Show more");
  press();
  expect(line()).toBe("40 of 45Show more");
  rerender(<List all={58} />);
  expect(line()).toBe("20 of 58Show more");
});

test("a page that has all rows shows as many more as come in, so that none goes away", () => {
  const { rerender } = render(<List whole all={null} />);
  // Those that it begins with are no new ones.
  rerender(<List whole all={57} />);
  expect(line()).toBe("20 of 57Show more");
  rerender(<List whole all={59} />);
  expect(line()).toBe("22 of 59Show more");
  press();
  expect(line()).toBe("42 of 59Show more");
  rerender(<List whole all={60} />);
  expect(line()).toBe("43 of 60Show more");
  // What goes takes no other row along, and what comes after it neither.
  rerender(<List whole all={50} />);
  expect(line()).toBe("43 of 50Show more");
  rerender(<List whole all={51} />);
  expect(line()).toBe("44 of 51Show more");
  rerender(<List whole all={30} filter="fees" />);
  expect(line()).toBe("20 of 30Show more");
});

test("whoever asks for more goes on with the first new row", () => {
  render(<List all={30} />);
  press();
  expect(more()).toBeNull();
  expect(document.activeElement?.textContent).toBe("row 21");
});

test("a row that comes late takes no focus from a person who went on", () => {
  /** The rows arrive when the test says so. */
  function Late({ shown }: { shown: number }) {
    const soFar = useSoFar();
    return (
      <>
        <input aria-label="Find" />
        <LongList soFar={soFar} shown={shown} of={57}>
          <RowsUpTo count={shown} />
        </LongList>
      </>
    );
  }
  const { rerender } = render(<Late shown={20} />);
  press();
  const field = screen.getByLabelText("Find");
  act(() => {
    field.focus();
  });
  rerender(<Late shown={40} />);
  expect(document.activeElement).toBe(field);
  // Rows that nobody asked for take none either.
  more()?.focus();
  rerender(<Late shown={57} />);
  expect(document.activeElement).toBe(document.body);
});

test("in a talk the older ones come in above, and so the line stands there", () => {
  const soFar = { most: 20, further: () => undefined };
  const { container } = render(
    <LongList soFar={soFar} shown={20} of={24} upwards>
      <p>the first turn</p>
    </LongList>,
  );
  expect(container.firstElementChild?.textContent).toBe("20 of 24Show more");
});

test("what a person reads in a talk stays where it is when older turns come in", () => {
  /** A talk of 45 turns, the newest at its end. */
  function Talk() {
    const soFar = useSoFar({ all: 45 });
    const turns = Array.from({ length: 45 }, (_, at) => at + 1).slice(-soFar.most);
    return (
      <main style={{ overflowY: "auto" }}>
        <div role="log" style={{ overflowY: "auto" }}>
          <LongList soFar={soFar} shown={turns.length} of={45} upwards>
            {turns.map((turn) => (
              <article key={turn}>
                <a href={`#/${String(turn)}`}>turn {turn}</a>
              </article>
            ))}
          </LongList>
        </div>
      </main>
    );
  }
  render(<Talk />);
  // The talk has its full height here, as in a narrow window. So the page scrolls.
  const page = screen.getByRole("main");
  vi.spyOn(page, "scrollHeight", "get").mockReturnValue(4_500);
  const topOf = (turn: number) =>
    screen.getByText(`turn ${String(turn)}`).parentElement?.getBoundingClientRect().top;
  // A turn is 100 high, and the line above them 40.
  vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(function (
    this: Element,
  ) {
    let top = -page.scrollTop;
    for (let one = this.previousElementSibling; one; one = one.previousElementSibling) {
      top += one.matches("article") ? 100 : 40;
    }
    return { top } as DOMRect;
  });
  expect(topOf(26)).toBe(40);
  press();
  expect(line()).toBe("40 of 45Show more");
  expect(topOf(26)).toBe(40);
  // A person reads on upwards.
  expect(document.activeElement?.textContent).toBe("turn 25");
  page.scrollTop = 0;
  press();
  // The line is gone with the last part.
  expect(more()).toBeNull();
  expect(topOf(6)).toBe(40);
  expect(document.activeElement?.textContent).toBe("turn 5");
});
