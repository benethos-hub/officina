import type { Event } from "../api/types";
import { isOfMemory } from "../live/points";
import { isCommand } from "./CommandsOf";

export type Filter = "all" | "messages" | "tools" | "commands" | "points";

export const FILTERS: [Filter, string][] = [
  ["all", "All"],
  ["messages", "Messages"],
  ["tools", "Tools"],
  ["commands", "Commands"],
  ["points", "Points"],
];

const MESSAGES = new Set<Event["kind"]>([
  "agent_started",
  "model_responded",
  "message_taken",
  "message_not_taken",
  "agent_reminded",
  "compaction_failed",
  "compaction_not_done",
  "agent_paused",
  "agent_finished",
  "agent_failed",
]);

const TOOLS = new Set<Event["kind"]>([
  "tool_called",
  "tool_returned",
  "web_searched",
  "skill_load_ended",
]);

/** Say whether an event is shown under a filter. */
export function passes(event: Event, filter: Filter): boolean {
  // A mark says what its agent still sees. So it stands under every filter.
  if (event.kind === "agent_compacted") return true;
  switch (filter) {
    case "all":
      return true;
    case "messages":
      return MESSAGES.has(event.kind);
    case "tools":
      return TOOLS.has(event.kind);
    case "commands":
      return isCommand(event) || event.kind === "command_checked";
    case "points":
      return isMemoryCall(event);
  }
}

/** Say whether an event is the call of a tool of the memory, or what one gave back. */
export function isMemoryCall(event: Event): boolean {
  return (
    (event.kind === "tool_called" || event.kind === "tool_returned") &&
    isOfMemory(event.data.tool)
  );
}
