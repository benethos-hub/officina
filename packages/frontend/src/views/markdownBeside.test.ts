import { runInNewContext } from "node:vm";

import { build } from "vite";
import type { Rolldown } from "vite";
import { expect, test } from "vitest";

import { treeOf } from "./markdownTree";

/** The worker as the browser gets it, built with the settings of the web interface. */
async function built(): Promise<string> {
  const made = await build({
    logLevel: "silent",
    build: { write: false, rolldownOptions: { input: "src/views/markdownBeside.ts" } },
  });
  const [{ output }] = [made].flat() as [Rolldown.RolldownOutput];
  return output[0].code;
}

test("a worker has no document, and it answers each text with its tree", async () => {
  const listeners = new Map<string, (event: { data: string }) => void>();
  const answers: unknown[] = [];
  // A worker has these two, and no part of a page.
  runInNewContext(await built(), {
    addEventListener: listeners.set.bind(listeners),
    postMessage: (tree: unknown) => answers.push(tree),
  });
  const texts = ["Fees &amp; *rules*", ">".repeat(200)];
  for (const data of texts) listeners.get("message")?.({ data });
  expect(JSON.stringify(answers)).toBe(JSON.stringify(texts.map(treeOf)));
});
