import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { FakeGrowth } from "./fakeGrowth";
import { History, NoField, Pinned, Said, Talk } from "./History";
import { Beside, Columns } from "./Page";

beforeEach(() => {
  FakeGrowth.all = [];
});

afterEach(cleanup);

test("a history stays at its end until a person scrolls up", () => {
  render(
    <Talk>
      <History label="Talk">
        <p>first</p>
      </History>
    </Talk>,
  );
  const history = screen.getByRole("log", { name: "Talk" });
  const size = vi.spyOn(history, "scrollHeight", "get");
  function grow(height: number) {
    size.mockReturnValue(height);
    FakeGrowth.grow();
    return history.scrollTop;
  }
  expect(grow(500)).toBe(500);
  expect(grow(900)).toBe(900);
  // The field below it grew. Nothing in the history did.
  history.scrollTop = 840;
  FakeGrowth.grow(history);
  expect(history.scrollTop).toBe(900);
  history.scrollTop = 200;
  fireEvent.scroll(history);
  expect(grow(1200)).toBe(200);
  // Back at the end it follows again.
  history.scrollTop = 1200;
  fireEvent.scroll(history);
  expect(grow(1500)).toBe(1500);
  cleanup();
  expect(FakeGrowth.all).toEqual([]);
});

test("what a person opens stays in sight from its beginning", () => {
  render(
    <Talk>
      <History label="Talk">
        <details>
          <summary>Result</summary>
          <p>7 passed</p>
        </details>
      </History>
    </Talk>,
  );
  const history = screen.getByRole("log", { name: "Talk" });
  const part = screen.getByRole("group");
  vi.spyOn(history, "clientHeight", "get").mockReturnValue(300);
  const size = vi.spyOn(history, "scrollHeight", "get");
  const box = vi.spyOn(part, "getBoundingClientRect");
  // The part begins 400 below the top of the history. What follows it is new.
  const grow = (height: number, more = 0) => {
    box.mockImplementation(() => ({ top: 400 - history.scrollTop, height }) as DOMRect);
    size.mockReturnValue(400 + height + more);
    FakeGrowth.grow();
    return history.scrollTop;
  };
  expect(grow(20)).toBe(120);
  fireEvent.click(screen.getByText("Result"));
  // A short one is shown whole. The history is still at its end.
  expect(grow(80)).toBe(180);
  // What it holds can come later. Its beginning does not go beyond the top.
  expect(grow(900)).toBe(388);
  expect(grow(900, 200)).toBe(388);
  // Back at the end the history follows again, also when the part gets higher.
  history.scrollTop = 1200;
  fireEvent.scroll(history);
  expect(grow(900, 300)).toBe(1300);
  expect(grow(1000, 300)).toBe(1400);
  // A browser can hold what stands below the part. Then the part goes up instead.
  fireEvent.click(screen.getByText("Result"));
  expect(grow(20)).toBe(120);
  fireEvent.click(screen.getByText("Result"));
  history.scrollTop = 1000;
  expect(grow(900)).toBe(388);
  history.scrollTop = 200;
  fireEvent.scroll(history);
  fireEvent.click(screen.getByText("Result"));
  expect(grow(20)).toBe(200);
  fireEvent.click(screen.getByText("Result"));
  history.scrollTop = 1080;
  expect(grow(900)).toBe(200);
});

test("in a narrow window the page stays at the field below the history", () => {
  const { container } = render(
    <Columns>
      <Talk>
        <History label="Talk">
          <p>first</p>
        </History>
        <p>the field</p>
      </Talk>
      <Beside label="Beside it">more</Beside>
    </Columns>,
  );
  const page = container.querySelector<HTMLElement>(".columns");
  const talk = container.querySelector<HTMLElement>(".talk");
  if (page === null || talk === null) throw new Error("The page is not there.");
  // The page is 800 high and scrolls as a whole.
  page.style.overflowY = "auto";
  vi.spyOn(page, "getBoundingClientRect").mockReturnValue({ bottom: 800 } as DOMRect);
  const end = vi.spyOn(talk, "getBoundingClientRect");
  const grow = (height: number) => {
    end.mockImplementation(() => ({ bottom: height - page.scrollTop }) as DOMRect);
    FakeGrowth.grow();
    return page.scrollTop;
  };
  const scrollTo = (top: number) => {
    page.scrollTop = top;
    fireEvent.scroll(page);
  };
  // All of a short talk is in sight. It begins at its top.
  expect(grow(500)).toBe(0);
  expect(grow(2000)).toBe(1200);
  scrollTo(300);
  expect(grow(2400)).toBe(300);
  scrollTo(1600);
  expect(grow(2600)).toBe(1800);
  // A person reads what stands below the talk.
  scrollTo(2100);
  expect(grow(2700)).toBe(2100);
  scrollTo(1900);
  expect(grow(2800)).toBe(2000);
});

test("what a person wrote stands on its own side", () => {
  render(
    <>
      <Said side="mine" who="You, 10:01">
        The flat rate is 6 euros.
      </Said>
      <Said side="theirs" who="Coordinator, task 1">
        Add weekend rates.
      </Said>
      <Pinned label="Waiting for you">a question</Pinned>
      <NoField>The thread is closed.</NoField>
    </>,
  );
  const mine = screen.getByText("The flat rate is 6 euros.");
  expect(mine.className).toBe("said mine");
  expect(mine.querySelector("small")?.textContent).toBe("You, 10:01");
  expect(screen.getByText("Add weekend rates.").className).toBe("said theirs");
  expect(screen.getByRole("region", { name: "Waiting for you" }).className).toBe("pinned");
  expect(screen.getByText("The thread is closed.").className).toBe("nofield");
});

test("what a person can do about it stands below that line", () => {
  render(<NoField way={<button type="button">Open it again</button>}>It is closed.</NoField>);
  const line = screen.getByText("It is closed.");
  expect(line.tagName).toBe("P");
  expect(line.parentElement?.className).toBe("nofield");
  expect(line.nextElementSibling).toBe(screen.getByRole("button", { name: "Open it again" }));
});
