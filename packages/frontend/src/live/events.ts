// One run: its events in the order in which the server stored them, and its
// agents.

import { useEffect, useRef, useState } from "react";

import type { Agent, AgentChanged, Event, NamedUser } from "../api/types";
import { connect } from "./live";

export type ToolReturned = Extract<Event, { kind: "tool_returned" }>;
export type CommandChecked = Extract<Event, { kind: "command_checked" }>;
export type SkillLoadEnded = Extract<Event, { kind: "skill_load_ended" }>;

/** Add events by their position. A known position is ignored. */
export function mergeEvents(known: Event[], incoming: Event[]): Event[] {
  const [event, ...more] = incoming;
  // Nearly each event is the next one. A look at all others is slow in a long run.
  if (event !== undefined && more.length === 0 && event.position > newestOf(known)) {
    return [...known, event];
  }
  const positions = new Set(known.map((event) => event.position));
  const merged = [...known];
  for (const event of incoming) {
    if (positions.has(event.position)) continue;
    positions.add(event.position);
    merged.push(event);
  }
  if (merged.length === known.length) return known;
  return merged.sort((one, other) => one.position - other.position);
}

function newestOf(events: Event[]): number {
  return events.at(-1)?.position ?? 0;
}

/**
 * Find the result of each tool call, by the position of the call.
 *
 * A result belongs to a call of the same turn. A model may use the id of a
 * call again in a later answer. The result then belongs to the oldest call
 * with its id that has none.
 */
export function pairResults(events: Event[]): Map<number, ToolReturned> {
  return pairWithCalls(events, (event) => event.kind === "tool_returned");
}

/** Find what the check said about the command of a call, in the same way. */
export function pairChecks(events: Event[]): Map<number, CommandChecked> {
  return pairWithCalls(events, (event) => event.kind === "command_checked");
}

/** Find how it went when a call loaded a skill, in the same way. */
export function pairLoads(events: Event[]): Map<number, SkillLoadEnded> {
  return pairWithCalls(events, (event) => event.kind === "skill_load_ended");
}

function pairWithCalls<Kind extends ToolReturned | CommandChecked | SkillLoadEnded>(
  events: Event[],
  isWanted: (event: Event) => event is Kind,
): Map<number, Kind> {
  const waiting = new Map<string, number[]>();
  const results = new Map<number, Kind>();
  for (const event of events) {
    if (event.kind !== "tool_called" && !isWanted(event)) continue;
    const key = JSON.stringify([event.agent_id, event.turn, event.data.call_id]);
    if (event.kind === "tool_called") {
      waiting.set(key, [...(waiting.get(key) ?? []), event.position]);
      continue;
    }
    const call = waiting.get(key)?.shift();
    if (call !== undefined) results.set(call, event);
  }
  return results;
}

/**
 * Find the answers whose text is the result of their agent. An agent ends with such an
 * answer, or with the call of a tool that holds its result.
 */
export function answersAtEnd(events: Event[]): Set<number> {
  const newest = new Map<string, Extract<Event, { kind: "model_responded" }>>();
  const found = new Set<number>();
  for (const event of events) {
    if (event.kind === "model_responded") newest.set(event.agent_id, event);
    if (event.kind !== "agent_finished") continue;
    const answer = newest.get(event.agent_id);
    const result = event.data.result.text;
    if (answer !== undefined && result !== "" && answer.data.text.text === result) {
      found.add(answer.position);
    }
  }
  return found;
}

/**
 * Find the person who ended the newest pause of each agent, by the position of the event with
 * which the agent went on. Nothing is found when the server ended it. The server does not say
 * who ended an older one.
 */
export function whoEndedPauses(events: Event[], agents: Agent[]): Map<number, NamedUser> {
  const found = new Map<number, NamedUser>();
  for (const agent of agents) {
    const person = agent.went_on_by_user;
    if (person === null) continue;
    const own = events.filter((event) => event.agent_id === agent.id && isOfPause(event));
    // The agent names the person before its event is there. Until then no event has the name.
    if (own.at(-1)?.kind === "agent_paused" && agent.state !== "paused") continue;
    const end = own.findLast((event) => event.kind === "agent_went_on");
    if (end !== undefined) found.set(end.position, person);
  }
  return found;
}

/** Whether a pause begins or ends with an event. */
function isOfPause(event: Event): boolean {
  if (event.kind === "agent_went_on") return event.data.reason === "pause_over";
  return event.kind === "agent_paused";
}

/** Put a changed agent into the list. A new one goes to the end. */
export function mergeAgent(agents: Agent[], changed: Agent): Agent[] {
  if (agents.some((agent) => agent.id === changed.id)) {
    return agents.map((agent) => (agent.id === changed.id ? changed : agent));
  }
  return [...agents, changed];
}

export interface Timeline {
  events: Event[];
  /** The agents of the run, the oldest first. */
  agents: Agent[];
  connected: boolean;
  /** The server knows no such run. */
  unknown: boolean;
}

/**
 * The largest position that the server takes. The live connection of a run sends the events
 * after the position that it names, and each agent of the run whenever it has changed. No
 * event has a later position than this one, so such a connection sends the agents alone.
 * A field of progress shows nothing of the events and joins so.
 */
export const AGENTS_ALONE = Number.MAX_SAFE_INTEGER;

/**
 * Follow one run, with its events after a position. The component that uses it stays with
 * that run.
 */
export function useTimeline(runId: string, after = 0): Timeline {
  const [events, setEvents] = useState<Event[]>([]);
  const [agents, setAgents] = useState<Agent[]>([]);
  const [connected, setConnected] = useState(false);
  const [unknown, setUnknown] = useState(false);
  const last = useRef(after);

  useEffect(() => {
    const run = encodeURIComponent(runId);
    return connect(() => `/api/live/runs/${run}?after=${String(last.current)}`, {
      opened() {
        setConnected(true);
      },
      message(data) {
        const event = data as Event | AgentChanged;
        if (event.kind === "agent_changed") {
          setAgents((known) => mergeAgent(known, event.agent));
          return;
        }
        last.current = Math.max(last.current, event.position);
        setEvents((known) => mergeEvents(known, [event]));
      },
      lost() {
        setConnected(false);
      },
      refused() {
        setUnknown(true);
      },
    });
  }, [runId]);

  return { events, agents, connected, unknown };
}
