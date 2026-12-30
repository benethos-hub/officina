import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import { useComesNear } from "./comesNear";
import { FakeSight } from "./fakeSight";

afterEach(() => {
  cleanup();
  FakeSight.open = true;
});

function Part() {
  const [part, near] = useComesNear<HTMLParagraphElement>();
  return <p ref={part}>{near ? "near" : "far"}</p>;
}

test("a part is near as soon as it comes into sight, and it stays so", () => {
  FakeSight.open = false;
  render(<Part />);
  expect(screen.getByText("far")).toBeTruthy();
  expect(FakeSight.all).toHaveLength(1);
  act(() => {
    FakeSight.see();
  });
  expect(screen.getByText("near")).toBeTruthy();
  // Nobody watches it any more.
  expect(FakeSight.all).toHaveLength(0);
});

test("a part that goes is not watched any more", () => {
  FakeSight.open = false;
  const { unmount } = render(<Part />);
  unmount();
  expect(FakeSight.all).toHaveLength(0);
});
