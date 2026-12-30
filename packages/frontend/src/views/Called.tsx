import type { Event } from "../api/types";
import { LongText } from "../blocks/LongText";
import { read } from "./given";
import type { Given } from "./given";
import { showHidden } from "./hidden";
import { Block, Named, withLines } from "./TextOfRun";
import "./run.css";
import "./turn.css";

type ToolCalled = Extract<Event, { kind: "tool_called" }>;

/** The tools whose arguments are shown one by one. Those of all others stay JSON. */
const TOOLS = [
  "run_command",
  "read_file",
  "write_file",
  "change_file",
  "spawn_agent",
  "read_page",
];

/** What a tool was called with. It is shown as it was given, and nothing is left out. */
export function Called({ call }: { call: ToolCalled }) {
  const { tool, arguments: written } = call.data;
  if (written.text === "{}") return null;
  const given = TOOLS.includes(tool) && !written.cut ? read(written.text) : null;
  if (given !== null) return <OneByOne given={given} />;
  return <Block text={written} hidden fold="What it was called with" />;
}

/** What the call has to do with. It stands in front. */
const SUBJECTS = ["path", "address", "type"];

/** Short arguments, as words behind it. */
const IN_WORDS: Record<string, (value: string) => string> = {
  place: (place) => `in ${place}`,
  workflow: (name) => `with the workflow ${name}`,
  begin_from: (agent) => `from the work of ${agent}`,
  first_line: (line) => `from line ${line}`,
  most_lines: (lines) => (lines === "1" ? "one line" : `at most ${lines} lines`),
};

/** Texts, each under its name. The new text of a change stands below the old one. */
const TEXTS: Record<string, string> = {
  text: "Text",
  passage: "Old text",
  new: "New text",
};

function OneByOne({ given }: { given: Given }) {
  const known = (name: string) => (isKnown(name, given[name]) ? String(given[name]) : null);
  const subjects = SUBJECTS.flatMap((name) => {
    const value = known(name);
    if (value === null) return [];
    return [
      <code key={name} className="branch">
        {showHidden(value)}
      </code>,
    ];
  });
  const words = Object.entries(IN_WORDS).flatMap(([name, say]) => {
    const value = known(name);
    return value === null ? [] : [say(showHidden(value))];
  });
  const [command, task] = [known("command"), known("task")];
  // An argument that this page does not know, or one of another form than it has.
  const rest = Object.entries(given).filter(([name, value]) => !isKnown(name, value));
  return (
    <div className="called">
      {subjects.length + words.length > 0 && (
        <p>
          {subjects} {words.join(", ")}
        </p>
      )}
      {command !== null && (
        <LongText
          text={showHidden(command)}
          whole={withLines("The whole command", command)}
          code
        />
      )}
      {task !== null && (
        <div className="quoted">
          <LongText text={showHidden(task)} whole={withLines("The whole task", task)} />
        </div>
      )}
      {Object.entries(TEXTS).map(([name, title]) => {
        const text = known(name);
        if (text === null) return null;
        return <Named key={name} name={title} text={{ text, cut: false }} hidden />;
      })}
      {rest.length > 0 && (
        <Block
          text={{ text: rest.map(asJson).join("\n"), cut: false }}
          hidden
          fold="What else it was called with"
        />
      )}
    </div>
  );
}

const KNOWN = [
  ...SUBJECTS,
  ...Object.keys(IN_WORDS),
  ...Object.keys(TEXTS),
  "command",
  "task",
];

/** Whether an argument has a form of its own here. Spaces alone would look like nothing. */
function isKnown(name: string, value: unknown): boolean {
  if (typeof value === "number") return Object.hasOwn(IN_WORDS, name);
  if (value === "") return Object.hasOwn(TEXTS, name);
  return typeof value === "string" && value.trim() !== "" && KNOWN.includes(name);
}

function asJson([name, value]: [string, unknown]): string {
  return `${name}: ${JSON.stringify(value)}`;
}
