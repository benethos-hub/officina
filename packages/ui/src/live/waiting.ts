// What waits for a person.

import type { WaitingForPerson } from "../api/types";
import { useLoaded } from "./loaded";

/** The questions and the commands of all runs, the oldest first. */
export function useWaiting(): WaitingForPerson[] | null {
  return useLoaded<WaitingForPerson[]>(
    "/api/waiting",
    (change) => change.what === "waiting",
  ).data;
}
