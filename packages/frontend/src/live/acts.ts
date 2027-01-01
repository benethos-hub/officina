// What a coordinator did in a run of the console.

import type { Event, NamedUser } from "../api/types";
import type { ToolReturned } from "./events";
import { useLoaded } from "./loaded";
import { noteIn } from "./notes";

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
  "add_link",
  "remove_link",
  "remove_result",
  "save_attachment",
  "remove_attachment",
  "add_folder",
  "remove_folder",
  "change_instructions",
  "save_text",
  "change_project_file",
  "ask_above",
] as const;

/** What these saved stands below the answer of the run. So only a refusal counts here. */
const WITH_FILES = new Set<string>(["save_text", "change_project_file"]);

/** What a tool of the memory did when its answer names a note. */
const TO_NOTES = {
  write_note: "wrote_note",
  change_point: "changed_note",
  take_back_point: "took_note_back",
} as const;
type ToolForNotes = keyof typeof TO_NOTES;

export interface Act {
  position: number;
  /**
   * Its tool, or what it did with a note of the memory, with a link that was there or with
   * a result that a person confirms.
   */
  did:
    | (typeof TOOLS)[number]
    | (typeof TO_NOTES)[ToolForNotes]
    | "changed_link"
    | "checked_result";
  /** The thread, by its short name or by the title that a new one got. */
  thread: { short: string } | { title: string } | null;
  /** The number of a note. */
  note: number | null;
  /** The name of a link, a file or a folder, or that of a note from the time when it had one. */
  name: string | null;
  /** The address of a link. */
  address: string | null;
  /** The address that a link had before it got this one. */
  before: string | null;
  /** With its new address the link may not lead inside the network of the workers. */
  lostInside: boolean;
  /** What the server said of a file or a folder that it removed: what went and what stays. */
  gone: string | null;
  /** What it wrote. For the instructions it is what came in, and null when a passage only went. */
  text: string | null;
  /** The passage of the instructions that went. Null when a text was added at their end. */
  went: string | null;
  /** All the instructions as they were before. Empty when there were none. */
  earlier: string | null;
  /** Why it took a note back. Empty when it gave no reason. */
  reason: string;
  /** What a person answered to its question. */
  answer: string | null;
  /** The user who answered, when the server knows one. */
  answeredBy: NamedUser | null;
  /** Why it was not done, or null. */
  refused: string | null;
}

/** Find the acts among the events of a run. A call without a result is left out. */
export function actsIn(events: Event[]): Act[] {
  return events.flatMap((event) => {
    if (event.kind !== "tool_called") return [];
    const { tool, call_id: call } = event.data;
    const returned = resultOf(event.position, call, events);
    if (returned === undefined) return [];
    const result = returned.data;
    // The answer of a person can begin like that too. So the tool counts first.
    const note =
      isForNotes(tool) && result.succeeded ? noteIn(result.result.text) : null;
    const old = result.succeeded ? addressIn(result.result.text) : null;
    const did =
      isForNotes(tool) && note !== null
        ? TO_NOTES[tool]
        : tool === "add_link" && old !== null
          ? "changed_link"
          : tool === "close_thread" && result.result.text.includes(FOR_A_PERSON)
            ? "checked_result"
            : TOOLS.find((one) => one === tool);
    if (did === undefined || (WITH_FILES.has(did) && result.succeeded)) return [];
    const given = read(event.data.arguments.text);
    const removed = REMOVED[did];
    const short = given("thread");
    const title = given("title")?.trim();
    const name = given("name");
    return {
      position: event.position,
      did,
      thread:
        short !== undefined ? { short } : title !== undefined ? { title } : null,
      note,
      name: name ?? null,
      address: given("address") ?? (did === "remove_link" ? old : null),
      before: did === "changed_link" ? old : null,
      lostInside: did === "changed_link" && result.result.text.includes(LOST_INSIDE),
      gone:
        removed !== undefined && result.succeeded
          ? behindFirst(result.result.text, removed, name)
          : null,
      text:
        did === "change_instructions"
          ? filled(given("new"))
          : (given("task") ?? given("text") ?? given("answer") ?? given("question") ?? null),
      went: did === "change_instructions" ? filled(given("passage")) : null,
      earlier:
        did === "change_instructions" && result.succeeded
          ? earlierIn(result.result.text)
          : null,
      reason: did === "took_note_back" ? (given("reason") ?? "") : "",
      answer: tool === "ask_above" && result.succeeded ? result.result.text : null,
      answeredBy: returned.by_user,
      refused: result.succeeded ? null : result.result.text,
    };
  });
}

/** A text that says something, or null. */
function filled(text: string | undefined): string | null {
  return text === undefined || text.trim() === "" ? null : text;
}

/** Behind these words the server gives the instructions as they were. */
const BEFORE = " Before that they were:\n\n";
const NONE_BEFORE = " There were none before.";

/** The earlier instructions in the answer to a change of them, or null when it names none. */
function earlierIn(answer: string): string | null {
  const at = answer.indexOf(BEFORE);
  if (at >= 0) return answer.slice(at + BEFORE.length);
  return answer.endsWith(NONE_BEFORE) ? "" : null;
}

/** The server says so when it closed no thread, since a person confirms the result. */
const FOR_A_PERSON = "result waits for a person";

/** What the server says of a link that had this mark. The mark belongs to an address. */
const LOST_INSIDE = "does not lead into the network of the workers any more";

/**
 * The address alone in the last line of an answer. The server names one there that a link
 * has no more.
 */
function addressIn(answer: string): string | null {
  const last = answer.trimEnd().split("\n").at(-1) ?? "";
  return /^https?:\/\/\S+$/.test(last) ? last : null;
}

/**
 * What an answer says behind its first sentence, which says no more than that the file is
 * removed. An answer with other words stays whole.
 */
/** What the server calls the thing that each of these tools removes. */
const REMOVED: Partial<Record<Act["did"], string>> = {
  remove_result: "result",
  remove_attachment: "attachment",
  remove_folder: "folder",
};

/** What follows the first sentence of an answer, which says what the chip says already. */
function behindFirst(answer: string, what: string, name = ""): string {
  const first = `The ${what} ${name} is removed. `;
  return answer.startsWith(first) ? answer.slice(first.length) : answer;
}

function isForNotes(tool: string): tool is ToolForNotes {
  return Object.hasOwn(TO_NOTES, tool);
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
): ToolReturned | undefined {
  for (const event of events) {
    if (event.position <= call) continue;
    if (event.kind === "tool_called" && event.data.call_id === id) return undefined;
    if (event.kind === "tool_returned" && event.data.call_id === id) return event;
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
