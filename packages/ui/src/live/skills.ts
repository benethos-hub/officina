// The skills that the server read when it started.

import type { SkillList } from "../api/types";
import { useLoaded } from "./loaded";

/**
 * All skills of the server, with what is wrong. Null before the first load, and at a
 * server that is older than they are.
 */
export function useSkills(): SkillList | null {
  // An agent loads a skill in a run. A server that starts anew ends the connection, and
  // everything is loaded again after that.
  return useLoaded<SkillList>("/api/skills", (change) => change.what === "run").data;
}
