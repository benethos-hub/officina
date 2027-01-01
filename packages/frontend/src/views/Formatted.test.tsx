import { cleanup, render, screen, waitFor } from "@testing-library/react";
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

test("50 lists and 50 quotations in one another are formatted", () => {
  expect(shown(`${"- ".repeat(50)}x`).querySelectorAll("li")).toHaveLength(50);
  expect(shown(`${"> ".repeat(50)}x`).querySelectorAll("blockquote")).toHaveLength(50);
});

const around = (open: string, close: string, times: number) =>
  `${open.repeat(times)}a${close.repeat(times)}`;

// A browser can end the whole page when it draws a text that is nested too deep.
test.each([
  ["quotations", `${">".repeat(101)} x`],
  ["lists", `${"- ".repeat(101)}x`],
  ["numbered lists", `${"1. ".repeat(101)}x`],
  ["lists in quotations", `${"> - 3. ".repeat(101)}x`],
  ["stars", around("*", "*", 501)],
  ["underscores", around("_", "_", 501)],
  ["signs for which the library fails", ">".repeat(1_900)],
])("%s that are too deep in one another stay as they are", (_, text) => {
  const page = shown(`Words\n\n${text}`);
  expect(page.querySelector(".formatted > pre")?.textContent).toBe(`Words\n\n${text}`);
  expect(page.querySelector(".formatted > *")?.className).toBe("");
});

test("a table that grows to very many cells stays as it is", () => {
  // Each row gets as many cells as the first one.
  const wide = `${"|a".repeat(240)}|\n${"|-".repeat(240)}|\n${"a\n".repeat(460)}`;
  expect(shown(wide).querySelector("pre")?.textContent).toBe(wide);
});

test.each([
  ["pictures in one another", around("![", "](b.png)", 100)],
  ["links in one another", around("[", "](https://example.org)", 60)],
  ["pictures over many lines", around("![\n", "](b.png)", 100)],
  ["stars around a word", around("*", "*", 150)],
  ["a line of stars", "*".repeat(120)],
  ["a line of dashes below a list", `${"- one\n".repeat(60)}\n${"-".repeat(60)}`],
  ["pictures side by side", "![a](b.png) ".repeat(150)],
  ["a long list of tasks", "- [ ] one\n- [x] two\n".repeat(60)],
  ["brackets that stay open", "It takes [0, 9).\n".repeat(60)],
])("%s are formatted", (_, text) => {
  expect(shown(text).querySelector("pre")).toBeNull();
});

/** A text that is not formatted by the page itself. */
const long = (word: string) => `${`${word} `.repeat(1_000)}\n\n- *${word}*`;

test("a long text is formatted beside the page and stands there as it is meanwhile", async () => {
  const page = shown(long("one"));
  // The style of the page hides it at first, by this class.
  expect(page.querySelector(".formatted > pre.meanwhile")?.textContent).toBe(long("one"));
  await waitFor(() => {
    expect(page.querySelector("li > em")?.textContent).toBe("one");
  });
  expect(page.querySelector("pre")).toBeNull();
});

test("a long text that cannot be formatted stays as it is", async () => {
  const text = `${long("one")}\n\n${">".repeat(101)} x`;
  const page = shown(text);
  const asItIs = page.querySelector("pre");
  await waitFor(() => {
    expect(asItIs?.className).toBe("");
  });
  // It is the same part, so what a person marked in it stays marked.
  expect(page.querySelector("pre")).toBe(asItIs);
  expect(asItIs?.textContent).toBe(text);
});

test("a text that comes next shows nothing of the one before it", async () => {
  const { container: page, rerender } = render(<Formatted text={long("one")} />);
  await waitFor(() => {
    expect(page.querySelector("li")).toBeTruthy();
  });
  rerender(<Formatted text={long("two")} />);
  expect(page.textContent).toBe(long("two"));
  // This one comes before the other is done.
  rerender(<Formatted text={long("three")} />);
  await waitFor(() => {
    expect(page.querySelector("li")?.textContent).toBe("three");
  });
  rerender(<Formatted text="Some *words*" />);
  expect(page.querySelector("p > em")?.textContent).toBe("words");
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
