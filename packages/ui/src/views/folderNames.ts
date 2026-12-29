// The folders that a project names for its agents, by the rule of the server.

/** The most folders of a project. */
export const MAX_FOLDERS = 20;
const MAX_NAME = 100;

const RULE = /^[A-Za-z0-9][A-Za-z0-9._-]*$/;
// The parts of a workplace. The tools for files take a folder in the place of one.
const PARTS = new Set(["working-copy", "temp", "skills"]);

/** The names in a text with one in each line. Empty lines are left out. */
export function namesOf(text: string): string[] {
  return text
    .split("\n")
    .map((line) => line.trim())
    .filter((line) => line !== "");
}

/** Say why the server would refuse the names, or null when it takes them. */
export function whyNot(names: string[]): string | null {
  if (names.length > MAX_FOLDERS) {
    return `A project names at most ${String(MAX_FOLDERS)} folders.`;
  }
  for (const name of names) {
    if (name.length > MAX_NAME) {
      return `A name has at most ${String(MAX_NAME)} characters.`;
    }
    if (!RULE.test(name) || name.includes("..")) {
      return `"${name}" is no name of a folder. A name is one word of letters, digits, points, hyphens and underscores, and it begins with a letter or a digit.`;
    }
    if (PARTS.has(name.toLowerCase())) {
      return `"${name}" is the name of a part of a workplace. A folder needs another one.`;
    }
  }
  if (new Set(names).size < names.length) return "A name stands there twice.";
  return null;
}
