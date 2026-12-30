import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import { Formatted } from "./Formatted";

afterEach(cleanup);

function shown(text: string): HTMLElement {
  return render(<Formatted text={text} />).container;
}

test("the usual forms of Markdown are shown", () => {
  const page = shown(
    "# Plan\n\n**Two** threads:\n\n- `cars`\n- bikes\n\n| a | b |\n|---|---|\n| 1 | 2 |",
  );
  expect(page.querySelector("strong")?.textContent).toBe("Two");
  expect(page.querySelectorAll("li")).toHaveLength(2);
  expect(page.querySelector("li code")?.textContent).toBe("cars");
  expect(page.querySelectorAll("td")).toHaveLength(2);
  // The page has the first two levels.
  expect(screen.getByRole("heading", { name: "Plan", level: 3 })).toBeTruthy();
});

test("the lines of a paragraph stay in an answer and flow on in a file", () => {
  // The style of the page does it, by this class.
  const classOf = (ofFile: boolean) =>
    render(<Formatted text={"One\nparagraph."} ofFile={ofFile} />).container.firstElementChild
      ?.className;
  expect(classOf(false)).toBe("formatted");
  expect(classOf(true)).toBe("formatted offile");
});

test("a link opens a page of its own that knows nothing of this one", () => {
  shown("[here](https://example.org/a) and https://example.org/b");
  const links = screen.getAllByRole("link");
  expect(links.map((one) => one.getAttribute("href"))).toEqual([
    "https://example.org/a",
    "https://example.org/b",
  ]);
  for (const link of links) {
    // It looks like every other link.
    expect(link.className).toBe("link");
    expect(link.getAttribute("target")).toBe("_blank");
    expect(link.getAttribute("rel")).toBe("noopener noreferrer");
  }
  expect(links[0]?.title).toBe("https://example.org/a");
});

test.each([
  "javascript:alert(1)",
  "data:text/html,words",
  "/api/runs",
  "//example.org/a",
  "#/settings",
])("an address such as %s is no link", (address) => {
  const page = shown(`[here](${address})`);
  expect(page.textContent).toBe("here");
  expect(page.querySelector("a")).toBeNull();
});

test("a picture is not loaded and its address is shown", () => {
  const page = shown(
    "![A chart](https://example.org/a.png?of=me) ![](https://example.org/b.png)\n\n" +
      "![by name][one]\n\n[one]: https://example.org/c.png",
  );
  expect(page.querySelector("img")).toBeNull();
  expect(page.textContent).toContain("A chart (https://example.org/a.png?of=me)");
  expect(page.textContent).toContain("Picture (https://example.org/b.png)");
  expect(page.textContent).toContain("by name (https://example.org/c.png)");
});

test("HTML is text", () => {
  const html =
    '<img src="https://example.org/a.png" onerror="alert(1)">\n\n' +
    "words <b>of</b> <iframe src='https://example.org'></iframe>\n\n" +
    "<script>alert(1)</script>\n\n<style>body { display: none }</style>";
  const page = shown(html);
  expect(page.querySelector("img, b, iframe, script, style")).toBeNull();
  expect(page.textContent).toContain('onerror="alert(1)"');
  expect(page.textContent).toContain("<b>of</b>");
});
