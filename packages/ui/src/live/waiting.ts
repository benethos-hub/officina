// What waits for a person.

import type { HeldLine, WaitingForPerson } from "../api/types";
import { useLoaded } from "./loaded";
import type { Loaded } from "./loaded";

/** A question or a command of an agent, or a line that somebody has to let go on. */
export type Waiting = WaitingForPerson | HeldLine;

export function isLine(one: Waiting): one is HeldLine {
  return "held_by" in one;
}

export function isAsked(one: Waiting): one is WaitingForPerson {
  return !isLine(one);
}

export interface AllWaiting {
  /** What waits longest comes first. */
  waiting: Waiting[];
  /** Both lists are there, so nothing is missing. */
  complete: boolean;
}

/** Everything that waits for a person, in all projects. */
export function useWaiting(): AllWaiting {
  return useBoth("");
}

/** What waits in one project. */
export function useWaitingIn(projectId: string): AllWaiting {
  return useBoth(`?project=${encodeURIComponent(projectId)}`);
}

/** The questions and the commands of the agents alone. */
export function useAsked(): WaitingForPerson[] {
  return useList<WaitingForPerson>("/api/waiting").data ?? [];
}

function useBoth(query: string): AllWaiting {
  const asked = useList<WaitingForPerson>(`/api/waiting${query}`);
  const lines = useList<HeldLine>(`/api/waiting/lines${query}`);
  return {
    waiting: [...(asked.data ?? []), ...(lines.data ?? [])].sort(
      (one, other) => Date.parse(one.since) - Date.parse(other.since),
    ),
    // A server of an earlier version knows no held lines.
    complete: asked.data !== null && (lines.data !== null || lines.unknown),
  };
}

function useList<One extends Waiting>(path: string): Loaded<One[]> {
  return useLoaded<One[]>(path, (change) => change.what === "waiting");
}
