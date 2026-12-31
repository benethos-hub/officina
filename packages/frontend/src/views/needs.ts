// What a skill needs of the image of the sandbox, in words.

import type { SkillLoad } from "../api/types";

type Needs = NonNullable<SkillLoad["missing"]>;

/** Name programs and Python packages, or null when there are none. */
export function sayNeeds({ programs, python_packages: packages }: Needs): string | null {
  const parts = [name(programs, "program"), name(packages, "Python package")];
  const said = parts.filter((part) => part !== null);
  return said.length === 0 ? null : said.join(" and ");
}

/** Say what the image did not hold when an agent loaded a skill, or null for nothing. */
export function sayLacked(missing: Needs): string | null {
  const lacked = sayNeeds(missing);
  return lacked === null ? null : `The image of the sandbox lacked ${lacked}.`;
}

function name(all: string[], one: string): string | null {
  if (all.length === 0) return null;
  return `the ${one}${all.length === 1 ? "" : "s"} ${all.join(", ")}`;
}
