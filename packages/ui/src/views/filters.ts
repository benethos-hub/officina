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
  "agent_reminded",
  "agent_finished",
  "agent_failed",
]);

const TOOLS = new Set<Event["kind"]>(["tool_called", "tool_returned", "web_searched"]);

/** Say whether an event is shown under a filter. */
export function passes(event: Event, filter: Filter): boolean {
  switch (filter) {
    case "all":
      return true;
    case "messages":
      return MESSAGES.has(event.kind);
    case "tools":
      return TOOLS.has(event.kind);
    case "commands":
      return isCommand(event) || event.kind === "command_checked";
  }
}
