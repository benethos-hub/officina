// The projects, and what waits for a person.

import type { Project, WaitingForPerson } from "../api/types";
import { useLoaded } from "./loaded";

/** Every project in the order of their names, or null before the first load. */
export function useProjects(): Project[] | null {
  return useLoaded<Project[]>("/api/projects", (change) => change.what === "project")
    .data;
}

/** The questions and the commands of all runs, the oldest first. */
export function useWaiting(): WaitingForPerson[] | null {
  return useLoaded<WaitingForPerson[]>(
    "/api/waiting",
    (change) => change.what === "waiting",
  ).data;
}
