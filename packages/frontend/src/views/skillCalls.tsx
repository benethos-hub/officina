// What an agent did with a skill, in words for a person.

import type { ReactNode } from "react";

import type { Event } from "../api/types";
import type { SkillLoadEnded, ToolReturned } from "../live/events";
import { numberIn, read, textIn } from "./given";
import { showHidden } from "./hidden";
import { sayLacked } from "./needs";
import { Result } from "./TextOfRun";

interface Said {
  title: string;
  body: ReactNode;
}

/**
 * Say what a call for a skill did. Null stands for the call of any other tool, and for one
 * whose arguments cannot be read.
 */
export function saySkillCall(
  call: Extract<Event, { kind: "tool_called" }>,
  result: ToolReturned,
  load: SkillLoadEnded | undefined,
): Said | null {
  const { tool, arguments: written } = call.data;
  const given = read(written.text);
  if (given === null) return null;
  const { succeeded } = result.data;
  if (tool === "load_skill") {
    const skill = textIn(given, "name");
    if (skill === null) return null;
    return {
      title: sayLoaded(showHidden(skill), succeeded),
      body: (
        <>
          {/* What a skill lacks that was not loaded is part of the answer. */}
          {succeeded && load !== undefined && <Lacked load={load} />}
          <Result event={result} />
        </>
      ),
    };
  }
  if (tool === "read_skill_file") {
    const [skill, path] = [textIn(given, "skill"), textIn(given, "path")];
    if (skill === null || path === null) return null;
    const first = numberIn(given, "first_line") ?? 1;
    const from = first > 1 ? `, from line ${String(first)} on` : "";
    return {
      title:
        `The agent ${succeeded ? "read" : "could not read"} ${showHidden(path)}` +
        ` of the skill ${showHidden(skill)}${from}`,
      body: <Result event={result} />,
    };
  }
  return null;
}

/** Say how a load went, as the title of its event. */
export function sayLoaded(skill: string, loaded: boolean): string {
  return `The agent ${loaded ? "loaded" : "could not load"} the skill ${skill}`;
}

/** What the image of the sandbox did not hold when an agent loaded a skill, if anything. */
export function Lacked({ load: { data } }: { load: SkillLoadEnded }) {
  const lacked = data.missing === null ? null : sayLacked(data.missing);
  return lacked !== null && <p>{lacked}</p>;
}
