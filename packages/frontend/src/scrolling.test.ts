import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";

import { expect, test } from "vitest";

// What is placed absolutely, as a text for a screen reader, goes by the nearest part around it
// that has a position. When the part that scrolls has none, such a text far down makes the
// whole page longer than the window. The bar and the head then scroll away.

/** The parts that a style sheet lets scroll without a position of their own. */
function looseIn(text: string): string[] {
  return rulesThatScroll(text)
    .filter(({ says }) => !/position:\s*(relative|absolute|fixed|sticky)/.test(says))
    .map(({ part }) => part);
}

function rulesThatScroll(text: string): { part: string; says: string }[] {
  const rules = text.replaceAll(/\/\*.*?\*\//gs, "").matchAll(/([^{};]+)\{([^{}]*)\}/g);
  return [...rules]
    .map(([, part = "", says = ""]) => ({ part: part.trim().replaceAll(/\s+/g, " "), says }))
    .filter(({ says }) => /overflow(-[xy])?:[^;]*\b(auto|scroll)\b/.test(says));
}

test("every part that scrolls holds what is placed in it", () => {
  // The import of a style sheet is empty in a test, so the files are read.
  const here = import.meta.dirname;
  const sheets = readdirSync(here, { recursive: true, encoding: "utf-8" })
    .filter((name) => name.endsWith(".css"))
    .map((name) => ({ name, text: readFileSync(join(here, name), "utf-8") }));
  expect(sheets.flatMap(({ text }) => rulesThatScroll(text)).length).toBeGreaterThan(10);
  const wrong = sheets.flatMap(({ name, text }) =>
    looseIn(text).map((part) => `${name}: ${part}`),
  );
  expect(wrong).toEqual([]);
});

test("a part without a position is found, also in the rules for a narrow window", () => {
  const text = `
    /* .remark { overflow: auto; } */
    .held { position: relative; overflow: auto; }
    .cut { overflow: hidden; }
    .loose { min-height: 0; overflow: hidden auto; }
    @media (width < 1000px) {
      .narrow,
      .narrow.three { overflow-y: scroll; }
      .window { position: fixed; overflow: auto; }
    }`;
  expect(looseIn(text)).toEqual([".loose", ".narrow, .narrow.three"]);
});
