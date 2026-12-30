import { cleanup, render } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import { LetterSign } from "./LetterSign";

afterEach(cleanup);

function draw(letters: string): Element {
  const { container } = render(<LetterSign letters={letters} colour="blue" />);
  const sign = container.querySelector("svg");
  if (sign === null) throw new Error("there is no sign");
  return sign;
}

test("a sign has its colour and its letters, and a screen reader passes over it", () => {
  const sign = draw("DOCX");
  expect(sign.getAttribute("class")).toBe("lettersign blue");
  expect(sign.getAttribute("aria-hidden")).toBe("true");
  expect(sign.textContent).toBe("DOCX");
  expect(sign.querySelector(".tight")).toBeNull();
});

test("five letters stand closer, and more of them become lines", () => {
  expect(draw("PARTS").querySelector(".tight")?.textContent).toBe("PARTS");
  cleanup();
  const long = draw("GEOJSON");
  expect(long.textContent).toBe("");
  expect(long.querySelector(".lines")).toBeTruthy();
});
