// How a project stands: what waits for a person in it and what works.

import type { Project, Run } from "../api/types";
import type { Waiting } from "../live/waiting";

export interface Standing {
  /** The questions, the commands, the points and the held lines that wait for a person. */
  waiting: number;
  /** The runs that work or begin next. */
  working: number;
}

/** What waits for a person and what works, in all projects. */
export interface Everywhere {
  waiting: Waiting[];
  atWork: Run[];
}

/** Count for one project. */
export function standingOf(project: Project, { waiting, atWork }: Everywhere): Standing {
  const isIn = (one: { project_id: string | null }) => one.project_id === project.id;
  return { waiting: waiting.filter(isIn).length, working: atWork.filter(isIn).length };
}

/** Say it in a few words, as below the name of a project. */
export function sayStanding({ waiting, working }: Standing): string {
  const said = [];
  if (waiting > 0) said.push(`${String(waiting)} ${waiting === 1 ? "waits" : "wait"} for you`);
  if (working > 0) said.push(`${String(working)} ${working === 1 ? "works" : "work"}`);
  return said.length === 0 ? "At rest" : said.join(", ");
}
