// What waits for a person.

import type { WaitingForPerson } from "../api/types";
import { useLoaded } from "./loaded";

/** The questions and the commands of all runs, the oldest first. */
export function useWaiting(): WaitingForPerson[] | null {
  return useWaitingAt("/api/waiting");
}

/** Those of one project. */
export function useWaitingIn(projectId: string): WaitingForPerson[] | null {
  return useWaitingAt(`/api/waiting?project=${encodeURIComponent(projectId)}`);
}

function useWaitingAt(path: string): WaitingForPerson[] | null {
  return useLoaded<WaitingForPerson[]>(path, (change) => change.what === "waiting")
    .data;
}
