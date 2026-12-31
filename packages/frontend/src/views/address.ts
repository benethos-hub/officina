// The address of each page. It stands behind the # of the address of the
// interface, so the server needs to know none of them.

export type Page =
  // `entering` is the overview with the form for a new project.
  | { name: "overview" | "entering" | "waiting" | "working" | "unknown" }
  // The users of the server, the record of their sign-ins and the own user.
  | { name: "users" | "sign-ins" | "profile" }
  | { name: "user"; id: string }
  // What holds for all projects.
  | { name: "all-settings" }
  // The list of the chats, and a chat that has no text yet.
  | { name: "chats" | "new-chat" }
  // The pages of a project are known by the id of the project.
  | {
      name: "console" | "instructions" | "skills" | "settings" | "chat";
      id: string;
    }
  // `part` is the one of its parts that the page shows.
  | { name: "attachments"; id: string; part: Attached }
  | { name: "results"; id: string; part: PartOfResults }
  // `entry` is the number of the one entry that the page shows. `from` is the id of a
  // thread, of which it shows everything that came into the memory. `notes` begins with
  // the notes of the coordinator.
  | { name: "memory"; id: string; entry?: number; from?: string; notes?: boolean }
  // `point` is the number of one of its points, which is open then.
  | { name: "thread" | "run"; id: string; point?: number }
  // `outside` begins with the threads whose results were not brought in.
  | { name: "threads"; id: string; outside?: boolean };

/** The pages with what the agents of a project are given, in the order of their tabs. */
export const OF_CONTEXT = ["instructions", "memory", "attachments", "skills"] as const;

/** What a person attaches to a project. The page shows one kind at a time. */
export const ATTACHED = ["files", "links", "folders"] as const;
export type Attached = (typeof ATTACHED)[number];

/** What came out of a project. The page shows the saved files or the repository. */
export const OF_RESULTS = ["files", "repository"] as const;
export type PartOfResults = (typeof OF_RESULTS)[number];

type Single = Extract<Page, { id: string }>["name"];

// A project was a list of its own once. Its address still leads somewhere.
const LISTS = new Map<string, Page>([
  ["overview", { name: "overview" }],
  ["projects", { name: "overview" }],
  ["waiting", { name: "waiting" }],
  ["working", { name: "working" }],
  ["users", { name: "users" }],
  ["sign-ins", { name: "sign-ins" }],
  ["profile", { name: "profile" }],
  ["settings", { name: "all-settings" }],
  ["chats", { name: "chats" }],
]);
// A project opens with its console. The console had an address of its own once.
const SINGLE = new Map<string, Single>([
  ["projects", "console"],
  ["consoles", "console"],
  ["threads", "thread"],
  ["runs", "run"],
  ["users", "user"],
  ["chats", "chat"],
]);
const OF_PROJECT = new Map<string, Single>([
  ["threads", "threads"],
  ["outside", "threads"],
  // What the agents are given begins with the instructions.
  ["context", "instructions"],
  ["memory", "memory"],
  ["attachments", "attachments"],
  // The files of both sides had one page once.
  ["files", "attachments"],
  ["instructions", "instructions"],
  ["skills", "skills"],
  ["results", "results"],
  ["settings", "settings"],
]);

/** Return the page that an address names. The empty one names the first page. */
export function pageOf(hash: string): Page {
  const [, folder = "", id, part, within] =
    /^#?\/?([a-z-]*)(?:\/([\w-]+))?(?:\/([a-z]+|\d+))?(?:\/([\w-]+))?$/.exec(hash) ?? [];
  if (folder === "" && id === undefined) {
    return { name: hash.length > 2 ? "unknown" : "overview" };
  }
  if (id === undefined) return LISTS.get(folder) ?? { name: "unknown" };
  if (hash === NEW_PROJECT) return { name: "entering" };
  if (hash === NEW_CHAT) return { name: "new-chat" };
  if (within !== undefined) {
    if (folder !== "projects") return { name: "unknown" };
    if (part === "memory") return partOfMemory(id, within);
    if (part === "attachments") return partOfAttachments(id, within);
    if (part === "results" && within === "repository") {
      return { name: "results", id, part: "repository" };
    }
    // The memory had a card in the settings once.
    return part === "settings" && within === "memory"
      ? { name: "memory", id }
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
  if (name === "attachments" || name === "results") return { name, id, part: "files" };
  return name === "threads" ? { name, id, outside: part === "outside" } : { name, id };
}

/** The links or the folders. The files have the address of the page itself. */
function partOfAttachments(id: string, named: string): Page {
  return named === "links" || named === "folders"
    ? { name: "attachments", id, part: named }
    : { name: "unknown" };
}

/** One entry by its number, the notes, or what came from the thread of an id. */
function partOfMemory(id: string, named: string): Page {
  if (named === "notes") return { name: "memory", id, notes: true };
  if (!/^\d+$/.test(named)) return { name: "memory", id, from: named };
  const entry = Number(named);
  // A longer number is not kept exactly, and no entry has one.
  return Number.isSafeInteger(entry) ? { name: "memory", id, entry } : { name: "unknown" };
}

export const OVERVIEW = "#/overview";
export const NEW_PROJECT = "#/overview/new";
export const WAITING = "#/waiting";
export const WORKING = "#/working";
export const USERS = "#/users";
export const SIGN_INS = "#/sign-ins";
export const PROFILE = "#/profile";

/** The page of one user, for an administrator. */
export function userAddress(id: string): string {
  return `${USERS}/${id}`;
}
/** The settings for all projects. Those of one project have an address below it. */
export const ALL_SETTINGS = "#/settings";

export const CHATS = "#/chats";
/** A chat that begins with the first text that a person sends. */
export const NEW_CHAT = "#/chats/new";

export function chatAddress(id: string): string {
  return `${CHATS}/${id}`;
}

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

/**
 * Where Context leads: to the first of its pages. When something waits there for a person,
 * it waits in the memory, so Context leads to that.
 */
export function contextAddress(projectId: string, waiting: number): string {
  return waiting > 0 ? memoryAddress(projectId) : instructionsAddress(projectId);
}

export function memoryAddress(projectId: string): string {
  return `#/projects/${projectId}/memory`;
}

/** The page of one entry of the memory, or of one note of the coordinator. */
export function entryAddress(projectId: string, number: number): string {
  return `${memoryAddress(projectId)}/${String(number)}`;
}

/** The page of the memory with the notes of the coordinator in sight. */
export function notesAddress(projectId: string): string {
  return `${memoryAddress(projectId)}/notes`;
}

/** What came into the memory of a project from one of its threads. */
export function entriesFrom(projectId: string, threadId: string): string {
  return `${memoryAddress(projectId)}/${threadId}`;
}

/** One part of the attachments. The files stand first and have the address of the page. */
export function attachmentsAddress(projectId: string, part: Attached = "files"): string {
  const page = `#/projects/${projectId}/attachments`;
  return part === "files" ? page : `${page}/${part}`;
}

export function instructionsAddress(projectId: string): string {
  return `#/projects/${projectId}/instructions`;
}

export function skillsAddress(projectId: string): string {
  return `#/projects/${projectId}/skills`;
}

/** One part of the results. The saved files stand first and have the address of the page. */
export function resultsAddress(projectId: string, part: PartOfResults = "files"): string {
  const page = `#/projects/${projectId}/results`;
  return part === "files" ? page : `${page}/${part}`;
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
