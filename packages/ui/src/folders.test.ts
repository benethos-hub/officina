import { expect, test } from "vitest";

// The building blocks know nothing of the server and of the pages. So a page can
// use each of them, and none of them drags a page along.
const blocks = import.meta.glob<string>("./blocks/**/*.{ts,tsx}", {
  query: "?raw",
  import: "default",
  eager: true,
});

/** What a module imports from, each address once. */
function importsOf(text: string): string[] {
  const found = text.matchAll(/(?:\bfrom|\bimport)\s*\(?\s*["']([^"']+)["']/g);
  return [...new Set([...found].map(([, address]) => address ?? ""))];
}

test("the building blocks import none of api, live and views", () => {
  const modules = Object.entries(blocks);
  expect(modules.length).toBeGreaterThan(20);
  const wrong = modules.flatMap(([module, text]) =>
    importsOf(text)
      .filter((address) => /(^|\/)(api|live|views)(\/|$)/.test(address))
      .map((address) => `${module} imports ${address}`),
  );
  expect(wrong).toEqual([]);
});

test("an import of a page is found in every form", () => {
  const text = [
    'import { useProject } from "../live/projects";',
    "import type { Run } from '../api/types';",
    'import "../views/turn.css";',
    'const later = import("../views/Turn");',
    'import { Chip } from "./Chip";',
  ].join("\n");
  expect(importsOf(text)).toEqual([
    "../live/projects",
    "../api/types",
    "../views/turn.css",
    "../views/Turn",
    "./Chip",
  ]);
});
