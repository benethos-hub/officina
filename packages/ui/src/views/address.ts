// The address of each page. It stands behind the # of the address of the
// interface, so the server needs to know none of them.

export type Page =
  // `entering` is the overview with the form for a new project.
  | { name: "overview" | "entering" | "waiting" | "working" | "runs" | "unknown" }
  // The pages of a project are known by the id of the project.
  | { name: "console" | "files" | "settings"; id: string }
  // `entry` is the number of the one entry that the page shows.
  | { name: "memory"; id: string; entry?: number }
  // `point` is the number of one of its points, which is open then.
  | { name: "thread" | "run"; id: string; point?: number }
  // `outside` begins with the threads whose results were not brought in.
  | { name: "threads"; id: string; outside?: boolean };

type Single = Extract<Page, { id: string }>["name"];

// A project was a list of its own once. Its address still leads somewhere.
const LISTS = new Map<string, Page>([
  ["overview", { name: "overview" }],
  ["projects", { name: "overview" }],
  ["waiting", { name: "waiting" }],
  ["working", { name: "working" }],
  ["runs", { name: "runs" }],
]);
// A project opens with its console. The console had an address of its own once.
const SINGLE = new Map<string, Single>([
  ["projects", "console"],
  ["consoles", "console"],
  ["threads", "thread"],
  ["runs", "run"],
]);
const OF_PROJECT = new Map<string, Single>([
  ["threads", "threads"],
  ["outside", "threads"],
  ["memory", "memory"],
  ["files", "files"],
  ["settings", "settings"],
]);

/** Return the page that an address names. The empty one names the first page. */
export function pageOf(hash: string): Page {
  const [, folder = "", id, part, within] =
    /^#?\/?([a-z]*)(?:\/([\w-]+))?(?:\/([a-z]+|\d+))?(?:\/(\d+))?$/.exec(hash) ?? [];
  if (folder === "" && id === undefined) {
    return { name: hash.length > 2 ? "unknown" : "overview" };
  }
  if (id === undefined) return LISTS.get(folder) ?? { name: "unknown" };
  if (hash === NEW_PROJECT) return { name: "entering" };
  if (within !== undefined) {
    return folder === "projects" && part === "memory"
      ? { name: "memory", id, entry: Number(within) }
      : { name: "unknown" };
  }
  const single = SINGLE.get(folder);
  if ((single === "thread" || single === "run") && Number(part) > 0) {
    return { name: single, id, point: Number(part) };
  }
  const name =
    part === undefined
      ? single
      : folder === "projects"
        ? OF_PROJECT.get(part)
        : undefined;
  if (name === undefined) return { name: "unknown" };
  return name === "threads" ? { name, id, outside: part === "outside" } : { name, id };
}

/** Say whether two addresses name the same page. A page can have an older one. */
export function isSamePage(one: string, other: string): boolean {
  const [first, second] = [pageOf(one), pageOf(other)];
  if (first.name === "unknown" || first.name !== second.name) return false;
  return !("id" in first) || !("id" in second) || first.id === second.id;
}

export const OVERVIEW = "#/overview";
export const NEW_PROJECT = "#/overview/new";
export const WAITING = "#/waiting";
export const WORKING = "#/working";
export const RUNS = "#/runs";

/** The first page of a project, which is its console. */
export function projectAddress(id: string): string {
  return `#/projects/${id}`;
}

export function threadsAddress(projectId: string): string {
  return `#/projects/${projectId}/threads`;
}

/** The list of threads with those picked whose results were not brought in. */
export function outsideAddress(projectId: string): string {
  return `#/projects/${projectId}/outside`;
}

export function memoryAddress(projectId: string): string {
  return `#/projects/${projectId}/memory`;
}

/** The page of one entry of the memory. */
export function entryAddress(projectId: string, number: number): string {
  return `${memoryAddress(projectId)}/${String(number)}`;
}

export function filesAddress(projectId: string): string {
  return `#/projects/${projectId}/files`;
}

export function settingsAddress(projectId: string): string {
  return `#/projects/${projectId}/settings`;
}

export function threadAddress(id: string): string {
  return `#/threads/${id}`;
}

export function runAddress(id: string): string {
  return `#/runs/${id}`;
}

/** The page of a run with one of its points open. */
export function pointAddress(runId: string, number: number): string {
  return `${runAddress(runId)}/${String(number)}`;
}

/** The page of a thread with one of its points open. */
export function pointOfThread(threadId: string, number: number): string {
  return `${threadAddress(threadId)}/${String(number)}`;
}
