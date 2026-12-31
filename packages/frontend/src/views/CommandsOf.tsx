import { memo } from "react";

import type { Event } from "../api/types";
import type { CommandChecked } from "../live/events";
import { Chip } from "../blocks/Chip";
import type { Look } from "../blocks/Chip";
import { showHidden } from "./hidden";
import { inParts } from "./parts";
import { usePersons } from "./persons";

const LOOK: Record<CommandChecked["data"]["verdict"], [Look, string]> = {
  allow: ["ok", "allowed"],
  refuse: ["bad", "refused"],
  unsure: ["wait", "asks"],
};

const BY = { rules: "the rules", judge: "the judge" };

type ToolCalled = Extract<Event, { kind: "tool_called" }>;

/** The commands of an agent, and who decided on each. `events` are its own. */
export function CommandsOf({ events }: { events: Event[] }) {
  const calls = events.filter(isCommand);
  if (calls.length === 0) return null;
  const checks = lastChecks(events);
  return (
    <section aria-label="Commands">
      <h2>Commands</h2>
      {inParts(calls).map(([part, some]) => (
        <ul key={part} className="commands part">
          {some.map((call) => (
            <Command key={call.position} call={call} check={checks.get(call.position)} />
          ))}
        </ul>
      ))}
    </section>
  );
}

interface CommandProps {
  call: ToolCalled;
  check: CommandChecked | undefined;
}

/** One command. An agent that works for long has very many, so each stays as it is. */
const Command = memo(function Command({ call, check }: CommandProps) {
  return (
    <li>
      <Verdict check={check} />{" "}
      <code className="branch">{showHidden(commandOf(call.data.arguments.text))}</code>
    </li>
  );
});

function Verdict({ check }: { check: CommandChecked | undefined }) {
  const { inside } = usePersons();
  if (check === undefined) return <Chip look="idle">not checked yet</Chip>;
  const [look, words] = LOOK[check.data.verdict];
  const { stage, verdict } = check.data;
  // The judge is unsure, so a person is asked.
  if (verdict === "unsure") return <Chip look={look}>{`${words} a person`}</Chip>;
  const by = stage === "person" ? inside(check.by_user) : BY[stage];
  return <Chip look={look}>{`${words} by ${by}`}</Chip>;
}

/**
 * Find who spoke last about the command of each call, by the position of the call.
 *
 * A person decides after the judge, often in a later turn. A model may use the id
 * of a call again, so what is said belongs to the newest call with this id.
 */
function lastChecks(events: Event[]): Map<number, CommandChecked> {
  const calls = new Map<string, number>();
  const checks = new Map<number, CommandChecked>();
  for (const event of events) {
    if (event.kind === "tool_called") calls.set(event.data.call_id, event.position);
    if (event.kind !== "command_checked") continue;
    const call = calls.get(event.data.call_id);
    if (call !== undefined) checks.set(call, event);
  }
  return checks;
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
