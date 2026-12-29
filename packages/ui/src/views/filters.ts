import type { Event } from "../api/types";
import { isCommand } from "./CommandsOf";

export type Filter = "all" | "messages" | "tools" | "commands";

export const FILTERS: [Filter, string][] = [
  ["all", "All"],
  ["messages", "Messages"],
  ["tools", "Tools"],
  ["commands", "Commands"],
];

const MESSAGES = new Set<Event["kind"]>([
  "agent_started",
  "model_responded",
  "message_taken",
  "message_not_taken",
  "agent_finished",
  "agent_failed",
]);

/** Say whether an event is shown under a filter. */
export function passes(event: Event, filter: Filter): boolean {
  switch (filter) {
    case "all":
      return true;
    case "messages":
      return MESSAGES.has(event.kind);
    case "tools":
      return event.kind === "tool_called" || event.kind === "tool_returned";
    case "commands":
      return isCommand(event) || event.kind === "command_checked";
  }
}
