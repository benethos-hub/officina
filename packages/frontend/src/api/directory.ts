// The directory of a memory, as an agent gets it with its task.

import type { components } from "./schema";

/**
 * The lines in the order in which an agent gets them, how many characters they take, and how
 * many entries come in another way.
 */
export type Directory = components["schemas"]["MemoryDirectory"];

export function directoryPath(projectId: string): string {
  return `/api/projects/${encodeURIComponent(projectId)}/memory/directory`;
}
