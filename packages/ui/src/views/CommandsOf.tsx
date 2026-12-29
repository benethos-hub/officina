import type { Event } from "../api/types";
import type { CommandChecked } from "../live/events";
import { Chip } from "../blocks/Chip";
import type { Look } from "../blocks/Chip";
import { showHidden } from "./hidden";

const LOOK: Record<CommandChecked["data"]["verdict"], [Look, string]> = {
  allow: ["ok", "allowed"],
  refuse: ["bad", "refused"],
  unsure: ["wait", "asks"],
};

const BY = { rules: "by the rules", judge: "by the judge", person: "by a person" };

type ToolCalled = Extract<Event, { kind: "tool_called" }>;

/** The commands of an agent, and who decided on each. `events` are its own. */
export function CommandsOf({ events }: { events: Event[] }) {
  const calls = events.filter(isCommand);
  if (calls.length === 0) return null;
  return (
    <section aria-label="Commands">
      <h2>Commands</h2>
      <ul className="commands">
        {calls.map((call) => (
          <li key={call.position}>
            <Verdict check={lastCheck(call, events)} />{" "}
            <code className="branch">
              {showHidden(commandOf(call.data.arguments.text))}
            </code>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Verdict({ check }: { check: CommandChecked | undefined }) {
  if (check === undefined) return <Chip look="idle">not checked yet</Chip>;
  const [look, words] = LOOK[check.data.verdict];
  // The judge is unsure, so a person is asked.
  const by = check.data.verdict === "unsure" ? "a person" : BY[check.data.stage];
  return <Chip look={look}>{`${words} ${by}`}</Chip>;
}

/**
 * Find who spoke last about the command of a call.
 *
 * A person decides after the judge, often in a later turn. A model may use the id
 * of a call again, so what follows the next call with this id does not count.
 */
function lastCheck(call: ToolCalled, events: Event[]): CommandChecked | undefined {
  const id = call.data.call_id;
  let last: CommandChecked | undefined;
  for (const event of events) {
    if (event.position <= call.position) continue;
    if (event.kind === "tool_called" && event.data.call_id === id) break;
    if (event.kind === "command_checked" && event.data.call_id === id) last = event;
  }
  return last;
}

export function isCommand(event: Event): event is ToolCalled {
  return event.kind === "tool_called" && event.data.tool === "run_command";
}

/** Find the command in the arguments of its call. They can be cut off. */
function commandOf(text: string): string {
  try {
    const given = JSON.parse(text) as { command?: unknown };
    if (typeof given.command === "string") return given.command;
  } catch {
    // What there is of them is shown as it is.
  }
  return text;
}
