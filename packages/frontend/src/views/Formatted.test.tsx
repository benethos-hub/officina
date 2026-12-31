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

test("lists and quotations in one another are formatted up to 50 levels", () => {
  expect(shown(`${"- ".repeat(50)}x`).querySelectorAll("li")).toHaveLength(50);
  expect(shown(`${"> ".repeat(50)}x`).querySelectorAll("blockquote")).toHaveLength(50);
  // Each line is counted by itself, and a line across the page opens nothing.
  const lines = `${"- one\n".repeat(60)}\n${"-".repeat(60)}`;
  expect(shown(lines).querySelectorAll("li")).toHaveLength(60);
});

test("a text that goes deeper stands there as it is, and at once", () => {
  const text = `Words\n\n${"- ".repeat(25_000)}x`;
  const began = performance.now();
  const page = shown(text);
  expect(performance.now() - began).toBeLessThan(1000);
  expect(page.querySelector(".formatted > pre")?.textContent).toBe(text);
  expect(page.querySelector("li")).toBeNull();
});

test.each([">", "> ", "1. ", "2) ", "* ", "+ ", "> - 3. "])(
  "the signs %j can be too many too",
  (signs) => {
    const text = `  ${signs.repeat(51)}x`;
    expect(shown(text).querySelector("pre")?.textContent).toBe(text);
  },
);

const around = (open: string, close: string, times: number) =>
  `${open.repeat(times)}a${close.repeat(times)}`;

test.each([
  ["pictures", around("![", "](b.png)", 51)],
  ["links", around("[", "](https://example.org)", 51)],
  ["links by name", `${around("[", "][b]", 51)}\n\n[b]: https://example.org`],
  ["pictures over many lines", around("![\n", "](b.png)", 51)],
  ["stars", around("*", "*", 501)],
  ["underscores", around("_", "_", 501)],
])("%s that are too deep in one another stay as they are", (_, text) => {
  expect(shown(`Words\n\n${text}`).querySelector("pre")?.textContent).toBe(`Words\n\n${text}`);
});

test("pictures in pictures by the thousand stand there at once", () => {
  const text = around("![", "](b)", 2_600);
  const began = performance.now();
  expect(shown(text).querySelector("pre")?.textContent).toBe(text);
  expect(performance.now() - began).toBeLessThan(1000);
});

test.each([
  ["50 pictures in one another", around("![", "](b.png)", 50)],
  ["500 stars around a word", around("*", "*", 500)],
  ["a line of stars", "*".repeat(120)],
  ["many pictures side by side", "![a](b.png) ".repeat(200)],
  ["a long list of tasks", "- [ ] one\n- [x] two\n".repeat(60)],
  ["brackets that stay open", "It takes [0, 9).\n".repeat(60)],
])("%s are formatted", (_, text) => {
  expect(shown(text).querySelector("pre")).toBeNull();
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
