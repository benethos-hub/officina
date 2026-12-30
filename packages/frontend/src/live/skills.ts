// The skills that the server read when it started.

import type { Project, SkillList } from "../api/types";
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

/**
 * How many skills the agents of a project can load, or null at first. One that is on and
 * that no type of agent allows is left out.
 */
export function useCountOfSkills(chosen: Project["skills"]): number | null {
  // The server reads the skills when it starts, and that ends the connection.
  const list = useLoaded<SkillList>("/api/skills", () => false, { keep: true }).data;
  if (list === null || chosen === undefined) return null;
  const isOn = (name: string) => chosen === "all" || chosen.includes(name);
  return list.skills.filter(({ name, types }) => isOn(name) && types.length > 0).length;
}
