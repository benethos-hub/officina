// What a coordinator did in a run of the console.

import type { Event } from "../api/types";
import type { ToolReturned } from "./events";
import { useLoaded } from "./loaded";

/** The tools that change something or ask a person. What it only read is left out. */
const TOOLS = [
  "open_thread",
  "add_task",
  "message_thread",
  "answer_thread",
  "release_thread",
  "close_thread",
  "write_note",
  "remove_note",
  "ask_above",
] as const;

export interface Act {
  position: number;
  tool: (typeof TOOLS)[number];
  /** The thread, by its short name or by the title that a new one got. */
  thread: { short: string } | { title: string } | null;
  /** The name of a note. */
  note: string | null;
  /** What it wrote. */
  text: string | null;
  /** What a person answered to its question. */
  answer: string | null;
  /** Why it was not done, or null. */
  refused: string | null;
}

/** Find the acts among the events of a run. A call without a result is left out. */
export function actsIn(events: Event[]): Act[] {
  return events.flatMap((event) => {
    if (event.kind !== "tool_called") return [];
    const tool = TOOLS.find((one) => one === event.data.tool);
    if (tool === undefined) return [];
    const result = resultOf(event.position, event.data.call_id, events);
    if (result === undefined) return [];
    const given = read(event.data.arguments.text);
    const short = given("thread");
    const title = given("title")?.trim();
    return {
      position: event.position,
      tool,
      thread:
        short !== undefined ? { short } : title !== undefined ? { title } : null,
      note: given("name") ?? null,
      text: given("task") ?? given("text") ?? given("answer") ?? given("question") ?? null,
      answer: tool === "ask_above" && result.succeeded ? result.result.text : null,
      refused: result.succeeded ? null : result.result.text,
    };
  });
}

/**
 * Find the result of a call.
 *
 * The answer of a person comes in a later turn than its question. A model may use
 * the id of a call again, so what follows the next call with this id does not count.
 */
export function resultOf(
  call: number,
  id: string,
  events: Event[],
): ToolReturned["data"] | undefined {
  for (const event of events) {
    if (event.position <= call) continue;
    if (event.kind === "tool_called" && event.data.call_id === id) return undefined;
    if (event.kind === "tool_returned" && event.data.call_id === id) return event.data;
  }
  return undefined;
}

/** Read the arguments of a call. When they are cut off, none of them is known. */
function read(text: string): (name: string) => string | undefined {
  let known: Record<string, unknown> = {};
  try {
    known = JSON.parse(text) as Record<string, unknown>;
  } catch {
    // The page of the run shows what there is of them.
  }
  return (name) => {
    const value = known[name];
    return typeof value === "string" ? value : undefined;
  };
}

/** The events of a run that is at its end, or null before the first load. */
export function useStoredEvents(runId: string): Event[] | null {
  // The runs of a console are short. This is the most that the server gives at once.
  const path = `/api/runs/${encodeURIComponent(runId)}/events?limit=1000`;
  return useLoaded<Event[]>(path, () => false).data;
}
