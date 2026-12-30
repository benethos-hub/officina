// The folders that a project names for its agents, by the rule of the server.

/** The most folders of a project. */
export const MAX_FOLDERS = 20;
/** The most characters of the name of a folder. */
export const MAX_NAME = 100;

const RULE = /^[A-Za-z0-9][A-Za-z0-9._-]*$/;
// The parts of a workplace. The tools for files take a folder in the place of one.
const PARTS = new Set(["working-copy", "temp", "skills"]);

/**
 * Say why the server would refuse a name, or null when it takes it. Nothing is said while
 * the name is empty. `taken` are the names of the folders that the project has.
 */
export function whyNot(name: string, taken: string[]): string | null {
  if (name === "") return null;
  if (name.length > MAX_NAME) {
    return `A name has at most ${String(MAX_NAME)} characters.`;
  }
  if (!RULE.test(name) || name.includes("..")) {
    return `"${name}" is no name of a folder. A name is one word of letters, digits, points, hyphens and underscores, and it begins with a letter or a digit.`;
  }
  if (PARTS.has(name.toLowerCase())) {
    return `"${name}" is the name of a part of a workplace. A folder needs another one.`;
  }
  return taken.includes(name) ? `The project has a folder ${name} already.` : null;
}
