import { cleanup, render } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import { Called } from "./Called";

afterEach(cleanup);

function show(tool: string, given: unknown, cut = false) {
  const text = typeof given === "string" ? given : JSON.stringify(given);
  const { container } = render(
    <Called
      call={{
        position: 1,
        contract: 6,
        id: "event-1",
        run_id: "run",
        agent_id: "a",
        turn: 1,
        seq: 1,
        time: "2026-01-02T03:04:05Z",
        kind: "tool_called",
        data: { tool, call_id: "c", arguments: { text, cut } },
      }}
    />,
  );
  return container;
}

/** The words of a part, with one space where the page has some. */
function words(part: Element | null) {
  return part?.textContent.replace(/\s+/g, " ").trim();
}

const lines = (count: number) =>
  Array.from({ length: count }, (_, at) => `line ${String(at + 1)}`).join("\n");

test("a command is shown as it was given, with what nobody sees", () => {
  const page = show("run_command", { command: 'cd src\ngrep -n "a\\b" *.py \u202e# x' });
  expect(page.textContent).toBe('cd src\ngrep -n "a\\b" *.py \\u{202e}# x');
  expect(page.querySelector("pre")).toBeTruthy();
});

test("of a long command the first lines are shown", () => {
  const page = show("run_command", { command: lines(12) });
  expect(page.querySelector("pre.first")?.textContent).toBe(lines(6));
  expect(page.querySelector("summary")?.textContent).toBe("The whole command, 12 lines");
  expect(page.querySelector(".folded")?.textContent).toBe(lines(12));
});

test.each([
  ["read_file", { path: "src/a.py" }, "src/a.py"],
  [
    "read_file",
    { most_lines: 80, first_line: 120, path: "src/a.py", place: "temp" },
    "src/a.py in temp, from line 120, at most 80 lines",
  ],
  // A model can write a number as a text.
  [
    "read_file",
    { path: "a.py", first_line: "7", most_lines: 1 },
    "a.py from line 7, one line",
  ],
  [
    "read_page",
    { address: "https://example.org/a", first_line: 200 },
    "https://example.org/a from line 200",
  ],
  [
    "spawn_agent",
    { type: "engineer", task: "Add rates.", workflow: "change", begin_from: "1f2e" },
    "engineer with the workflow change, from the work of 1f2e",
  ],
])("short arguments of %s stand in one line: %j", (tool, given, said) => {
  const page = show(tool, given);
  expect(words(page.querySelector("p"))).toBe(said);
  // An address from outside is text and no link.
  expect(page.querySelector("a")).toBeNull();
});

test("a file that was written shows its path, and a long text is folded", () => {
  const page = show("write_file", { path: "docs/a.md", text: lines(12), place: "temp" });
  expect(words(page.querySelector("p"))).toBe("docs/a.md in temp");
  expect(page.querySelector("summary")?.textContent).toBe("Text, 12 lines");
  expect(page.querySelector(".folded")?.textContent).toBe(lines(12));
});

test("a change shows the old text above the new one", () => {
  const page = show("change_file", { new: "b\n", passage: 'a "1"\n', path: "a.py" });
  expect([...page.querySelectorAll(".result")].map((one) => one.textContent)).toEqual([
    'Old texta "1"\n',
    "New textb\n",
  ]);
});

test("a new text that is empty says so", () => {
  const page = show("change_file", { path: "a.py", passage: "a", new: "" });
  expect(page.textContent).toContain("New text: empty");
});

test("the task of a new agent shows its first lines", () => {
  const page = show("spawn_agent", { type: "engineer", task: lines(12) });
  expect(page.querySelector(".quoted p.first")?.textContent).toBe(lines(6));
  expect(page.querySelector("summary")?.textContent).toBe("The whole task, 12 lines");
});

test("what the page does not know stands below as name and value", () => {
  const given = {
    path: ["a.py", "b.py"],
    dry_run: true,
    first_line: null,
    text: " \n",
    note: 'say "a\u200b"\n',
    deep: { more: [1] },
  };
  const page = show("write_file", given);
  expect(page.textContent).toBe(
    'path: ["a.py","b.py"]\ndry_run: true\nfirst_line: null\ntext: " \\n"\n' +
      'note: "say \\"a\\u{200b}\\"\\n"\ndeep: {"more":[1]}',
  );
});

test("what was cut off, a call of another tool and one of no object stay as they are", () => {
  const cut = show("run_command", '{"command":"ls', true);
  expect(cut.textContent).toBe('{"command":"lsThe end of this text was cut off.');
  cleanup();
  expect(show("search_web", { question: "a" }).textContent).toBe('{"question":"a"}');
  cleanup();
  expect(show("run_command", "7").textContent).toBe("7");
  cleanup();
  expect(show("run_command", "{}").textContent).toBe("");
});
