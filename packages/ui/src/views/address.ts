// The address of each page. It stands behind the # of the address of the
// interface, so the server needs to know none of them.

export type Page =
  | { name: "waiting" | "projects" | "runs" | "unknown" }
  // A console is known by the id of its project.
  | { name: "project" | "console" | "thread" | "run"; id: string };

const LISTS = new Map<string, Page>([
  ["waiting", { name: "waiting" }],
  ["projects", { name: "projects" }],
  ["runs", { name: "runs" }],
]);
const SINGLE = new Map([
  ["projects", "project"],
  ["consoles", "console"],
  ["threads", "thread"],
  ["runs", "run"],
] as const);

/** Return the page that an address names. The empty one names the first page. */
export function pageOf(hash: string): Page {
  const [, folder = "", id] = /^#?\/?([a-z]*)(?:\/([\w-]+))?$/.exec(hash) ?? [];
  if (folder === "" && id === undefined) return { name: hash.length > 2 ? "unknown" : "projects" };
  if (id === undefined) return LISTS.get(folder) ?? { name: "unknown" };
  const name = SINGLE.get(folder as "projects" | "consoles" | "threads" | "runs");
  return name === undefined ? { name: "unknown" } : { name, id };
}

export const WAITING = "#/waiting";
export const PROJECTS = "#/projects";
export const RUNS = "#/runs";

export function projectAddress(id: string): string {
  return `#/projects/${id}`;
}

export function consoleAddress(projectId: string): string {
  return `#/consoles/${projectId}`;
}

export function threadAddress(id: string): string {
  return `#/threads/${id}`;
}

export function runAddress(id: string): string {
  return `#/runs/${id}`;
}
