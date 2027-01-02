// What waits for a person.

import type {
  HeldLine,
  PausedForPerson,
  PointQuestion,
  ResultToConfirm,
  WaitingForPerson,
  WaitingResult,
} from "../api/types";
import { useLoaded } from "./loaded";
import type { Loaded } from "./loaded";

/**
 * A question or a command of an agent, a line that somebody has to let go on, an agent
 * that is paused until somebody ends that, or a result or points for the memory of a
 * project on which a person decides. No run waits for the last two.
 */
export type Waiting =
  | WaitingForPerson
  | HeldLine
  | PausedForPerson
  | WaitingResult
  | PointQuestion;

export function isLine(one: Waiting): one is HeldLine {
  return "held_by" in one;
}

export function isResult(one: Waiting): one is WaitingResult {
  return "result_state" in one;
}

export function isOnPoints(one: Waiting): one is PointQuestion {
  return "points" in one;
}

export function isAsked(one: Waiting): one is WaitingForPerson {
  return "command" in one;
}

export function isPause(one: Waiting): one is PausedForPerson {
  return "pause_reason" in one;
}

export interface AllWaiting {
  /** What waits longest comes first. */
  waiting: Waiting[];
  /** All lists are there, so nothing is missing. */
  complete: boolean;
  /** The server does not have the request for one of them. */
  unknown: boolean;
}

/** Count what waits in the memory of one project. A question can be on several points. */
export function countInMemory(waiting: Waiting[], projectId: string): number {
  return waiting.filter((one) => isOnPoints(one) && one.project_id === projectId).length;
}

/** Everything that waits for a person, in all projects. */
export function useWaiting(): AllWaiting {
  return useEvery("");
}

/** What waits in one project. */
export function useWaitingIn(projectId: string): AllWaiting {
  return useEvery(ofProject(projectId));
}

/** The questions and the commands of the agents alone. */
export function useAsked(): WaitingForPerson[] {
  return useList<WaitingForPerson>("/api/waiting").data ?? [];
}

/** The agents that are paused until a person ends that. */
export function usePauses(): PausedForPerson[] {
  return useList<PausedForPerson>("/api/waiting/pauses").data ?? [];
}

/** The result of a thread that the coordinator checked, while a person has to confirm it. */
export function useResultToConfirm(projectId: string, threadId: string): ResultToConfirm | null {
  const { data } = useList<WaitingResult>(`/api/waiting/results${ofProject(projectId)}`);
  const found = data?.find((one) => one.thread_id === threadId);
  return found?.result_state === "to_confirm" ? found : null;
}

/** The points of one project on which a person decides. */
export function usePointsWaiting(projectId: string): PointQuestion[] {
  return usePoints(ofProject(projectId)).data ?? [];
}

function ofProject(id: string): string {
  return `?project=${encodeURIComponent(id)}`;
}

function useEvery(query: string): AllWaiting {
  const asked = useList<WaitingForPerson>(`/api/waiting${query}`);
  const lines = useList<HeldLine>(`/api/waiting/lines${query}`);
  const pauses = useList<PausedForPerson>(`/api/waiting/pauses${query}`);
  const results = useList<WaitingResult>(`/api/waiting/results${query}`);
  const points = usePoints(query);
  const later = [lines, pauses, results, points];
  return {
    waiting: [asked, ...later]
      .flatMap<Waiting>(({ data }) => data ?? [])
      .sort((one, other) => Date.parse(one.since) - Date.parse(other.since)),
    // A list that cannot be loaded keeps nobody waiting for the others.
    complete:
      asked.data !== null && later.every(({ data, unknown }) => data !== null || unknown),
    unknown: [asked, ...later].some(({ unknown }) => unknown),
  };
}

function useList<One extends Waiting>(path: string): Loaded<One[]> {
  return useLoaded<One[]>(path, (change) => change.what === "waiting");
}

/** Such a question also shows the instructions of its project. */
function usePoints(query: string): Loaded<PointQuestion[]> {
  return useLoaded<PointQuestion[]>(
    `/api/waiting/points${query}`,
    (change) => change.what === "memory" || change.what === "project",
  );
}
