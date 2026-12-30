import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import { HistoryMark } from "./HistoryMark";

afterEach(cleanup);

function mark(open?: boolean) {
  render(
    <HistoryMark
      title="The history of the engineer was compacted"
      about="81,400 tokens before, 14:02"
      {...(open === undefined ? {} : { open })}
    >
      <p>The fee is worked out in cents.</p>
    </HistoryMark>,
  );
  return screen.getByRole("group");
}

test("a mark names what happened and holds the summary closed", () => {
  const closed = mark();
  expect(closed.hasAttribute("open")).toBe(false);
  const line = closed.querySelector("summary");
  expect(line?.textContent).toBe(
    "The history of the engineer was compacted 81,400 tokens before, 14:02",
  );
  // The summary is there for whoever opens the mark.
  expect(closed.querySelector(".inmark")?.textContent).toBe("The fee is worked out in cents.");
});

test("a mark can be open from the start", () => {
  expect(mark(true).hasAttribute("open")).toBe(true);
});
