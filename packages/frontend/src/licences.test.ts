import { build } from "vite";
import type { Rolldown } from "vite";
import { expect, test, vi } from "vitest";

const PACKAGE = /.*\/node_modules\/((?:@[^/]+\/)?[^/]+)\//;

/** What the build makes, with the settings of the web interface. */
async function built(input?: string): Promise<Rolldown.RolldownOutput["output"]> {
  const made = await build({
    logLevel: "silent",
    build: { write: false, rolldownOptions: input ? { input } : {} },
  });
  const [{ output }] = [made].flat() as [Rolldown.RolldownOutput];
  return output;
}

function packagesIn(output: Rolldown.RolldownOutput["output"]): string[] {
  const modules = output.flatMap((file) => (file.type === "chunk" ? file.moduleIds : []));
  return modules.flatMap((id) => PACKAGE.exec(id.replaceAll("\\", "/"))?.[1] ?? []);
}

test("the build writes the licence of every package in the scripts into one file", async () => {
  // Under the name that the tests have, a few packages give a form for development.
  vi.stubEnv("NODE_ENV", "production");
  const pages = await built();
  const file = pages.find((one) => one.fileName === ".vite/license.md");
  const text = file?.type === "asset" ? String(file.source) : "";
  // Each package has a heading with its name, and the text of its licence below.
  const texts = new Map(
    text
      .split(/^## (?=\S+ - \d)/m)
      .slice(1)
      .map((part) => [part.split(" - ")[0], part.split("\n").slice(1).join("\n").trim()]),
  );
  // Vite does not look into the worker. So a package that is in the worker alone would be
  // missing in the file.
  const inTheWorker = packagesIn(await built("src/views/markdownBeside.ts"));
  expect(inTheWorker).toContain("unified");
  const used = new Set([...packagesIn(pages), ...inTheWorker]);
  expect(used).toContain("react-dom");
  expect([...used].filter((name) => !texts.get(name))).toEqual([]);
});
