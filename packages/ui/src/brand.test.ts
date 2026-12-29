import { afterEach, expect, test } from "vitest";

import { ICON, showIcon } from "./brand";

afterEach(() => {
  document.head.replaceChildren();
});

test("the tab of the browser gets the icon once", () => {
  showIcon();
  showIcon();
  const links = document.head.querySelectorAll<HTMLLinkElement>("link[rel='icon']");
  expect(links).toHaveLength(1);
  expect(links[0]?.getAttribute("href")).toBe(ICON);
  expect(ICON).toContain("svg");
});
