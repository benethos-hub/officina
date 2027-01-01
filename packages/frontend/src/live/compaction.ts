// What the events of a run say about the compacting of a history.

import { post } from "../api/post";
import type { Event, NamedUser, RunOfThread, Text } from "../api/types";
import { resultOf } from "./acts";

/** The most characters of what a person asks a summary to keep. */
export const MAX_KEEP = 1_000;

function wishOf(agentId: string): string {
  return `/api/agents/${encodeURIComponent(agentId)}/compaction`;
}

/**
 * Ask an agent to compact its history before its next request. Throws `RefusedError` when
 * the agent ended or did nothing since its beginning or its last mark.
 */
export async function askToCompact(agentId: string, keep: string): Promise<void> {
  await post(wishOf(agentId), { keep: keep.trim() === "" ? null : keep.trim() });
}

/**
 * Ask the server to sum up the talk of a console that is at rest. It enters a run for
 * that. Throws `RefusedError` when a run is unfinished or nothing is left to sum up.
 */
export async function askToFold(projectId: string, keep: string): Promise<void> {
  const path = `/api/projects/${encodeURIComponent(projectId)}/console/fold`;
  await post(path, { keep: keep.trim() === "" ? null : keep.trim() });
}

const UNFINISHED = new Set(["waiting", "opened", "running"]);

/** The first and the last run that a fold would sum up, by their places. */
export interface ToFold {
  from: number;
  to: number;
}

/**
 * What a person can ask to have summed up in a console now. Null when a run is unfinished,
 * or when no run that is no fold lies behind the newest fold. A run whose agent never
 * began is none of them, since the server sums up none of those.
 */
export function runsToFold(runs: RunOfThread[]): ToFold | null {
  // A server of an earlier version folds by itself alone.
  if (!runs.some((run) => run.keep !== undefined)) return null;
  if (runs.some((run) => UNFINISHED.has(run.state))) return null;
  const newest = runs.findLast(
    (run) => run.folds_to != null && run.state === "finished" && run.conversation != null,
  );
  const folded = newest?.folds_to ?? 0;
  // A server of an earlier version does not say whether an agent began.
  const left = runs.filter(
    (run) => run.began !== false && run.folds_to == null && run.place > folded,
  );
  const first = left[0];
  const last = left.at(-1);
  if (first === undefined || last === undefined) return null;
  return { from: first.place, to: last.place };
}

/** Take such a wish back. Throws `RefusedError` when the agent has begun with it. */
export async function takeWishBack(agentId: string): Promise<void> {
  await post(wishOf(agentId), undefined, "DELETE");
}

export type AgentCompacted = Extract<Event, { kind: "agent_compacted" }>;
/** Every event but a mark. A mark stands across the timeline and is no entry of it. */
export type Entry = Exclude<Event, AgentCompacted>;
/** What a request of a compaction is for. */
export type Purpose = "points" | "summary" | "shorter_summary";

/**
 * What the requests of a compaction are for, and their answers, by their positions. An
 * answer says nothing of it itself. It belongs to the request of its agent before it.
 */
export function purposesIn(events: Event[]): Map<number, Purpose> {
  const open = new Map<string, Purpose>();
  const purposes = new Map<number, Purpose>();
  for (const event of events) {
    if (event.kind === "model_requested") {
      const purpose = event.data.purpose;
      if (purpose === null) open.delete(event.agent_id);
      else {
        open.set(event.agent_id, purpose);
        purposes.set(event.position, purpose);
      }
    } else if (event.kind === "model_responded") {
      const purpose = open.get(event.agent_id);
      if (purpose !== undefined) purposes.set(event.position, purpose);
      open.delete(event.agent_id);
    }
  }
  return purposes;
}

/** Whether an answer holds a summary and no work of the agent. */
function isSummary(purpose: Purpose | undefined): boolean {
  return purpose === "summary" || purpose === "shorter_summary";
}

/**
 * The answers whose text a mark holds, by their positions. A summary that was too long
 * is in none.
 */
export function summariesInMarks(
  events: Event[],
  purposes: Map<number, Purpose>,
): Set<number> {
  const newest = new Map<string, number>();
  const inMarks = new Set<number>();
  for (const event of events) {
    if (event.kind === "model_responded" && isSummary(purposes.get(event.position))) {
      newest.set(event.agent_id, event.position);
    } else if (event.kind === "agent_compacted") {
      const summary = newest.get(event.agent_id);
      if (summary !== undefined) inMarks.add(summary);
      newest.delete(event.agent_id);
    }
  }
  return inMarks;
}

/**
 * The size of the context behind each mark, by the position of the mark. The mark does not
 * hold it. The next answer to a request of the work says what was sent.
 */
export function sizesBehindMarks(
  events: Event[],
  purposes: Map<number, Purpose>,
): Map<number, number> {
  const waiting = new Map<string, number>();
  const sizes = new Map<number, number>();
  for (const event of events) {
    if (event.kind === "agent_compacted") waiting.set(event.agent_id, event.position);
    else if (event.kind === "model_responded" && !purposes.has(event.position)) {
      const mark = waiting.get(event.agent_id);
      if (mark !== undefined) sizes.set(mark, event.data.input_tokens);
      waiting.delete(event.agent_id);
    }
  }
  return sizes;
}

/** The marks in the history of one agent, the oldest first. */
export function marksOf(events: Event[], agentId: string): AgentCompacted[] {
  return events.filter(
    (event): event is AgentCompacted =>
      event.kind === "agent_compacted" && event.agent_id === agentId,
  );
}

/** Whether an agent compacts its history in this moment. */
export function isCompacting(events: Event[], agentId: string): boolean {
  const purposes = purposesIn(events);
  for (const event of events.toReversed()) {
    if (event.agent_id !== agentId) continue;
    if (event.kind === "agent_compacted" || event.kind === "compaction_failed") return false;
    if (event.kind === "model_requested") return purposes.has(event.position);
    // After its last answer of a compaction an agent has no more to do for it.
    if (event.kind === "model_responded") return purposes.get(event.position) === "points";
  }
  return false;
}

/** What a mark keeps word for word, as the events before it hold it. */
export interface Kept {
  /** What persons wrote to the agent. */
  messages: { position: number; text: Text; time: string; by: NamedUser | null }[];
  /** What the agent asked the level above, each with the answer that it got. */
  answers: { position: number; question: string | null; answer: Text | null }[];
  /** The calls whose results the summary was written without, each with its tool. */
  leftOut: { id: string; tool: string | null }[];
}

/** Find what a mark names by an id among the events of its agent before it. */
export function keptBy(mark: AgentCompacted, events: Event[]): Kept {
  const { messages, answers, left_out: leftOut } = mark.data;
  const before = events.filter(
    (event) => event.agent_id === mark.agent_id && event.position < mark.position,
  );
  const tools = new Map<string, string>();
  const kept: Kept = { messages: [], answers: [], leftOut: [] };
  for (const event of before) {
    if (event.kind === "message_taken" && messages.includes(event.data.id)) {
      const { position, time, by_user: by } = event;
      kept.messages.push({ position, text: event.data.text, time, by });
    } else if (event.kind === "tool_called") {
      tools.set(event.data.call_id, event.data.tool);
      if (answers.includes(event.data.call_id)) {
        kept.answers.push({
          position: event.position,
          question: questionIn(event.data.arguments.text),
          answer: resultOf(event.position, event.data.call_id, before)?.data.result ?? null,
        });
      }
    }
  }
  kept.leftOut = leftOut.map((id) => ({ id, tool: tools.get(id) ?? null }));
  return kept;
}

/** The question in the arguments of a call that asks the level above. */
function questionIn(given: string): string | null {
  try {
    const { question } = JSON.parse(given) as { question?: unknown };
    return typeof question === "string" ? question : null;
  } catch {
    // The arguments were cut off. The timeline above the mark shows what there is of them.
    return null;
  }
}
