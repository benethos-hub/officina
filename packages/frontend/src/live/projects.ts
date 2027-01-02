// The projects and their threads.

import { post } from "../api/post";
import type {
  NewCredential,
  NewProject,
  Project,
  ProjectChange,
  ProjectInList,
  ProjectList,
  Thread,
  ThreadInPage,
  ThreadPage,
} from "../api/types";
import { useLoaded } from "./loaded";
import type { Loaded, Options } from "./loaded";
import { readSomeThreads } from "./pages";

/** The address of one project in the API. */
export function apiPathOfProject(id: string): string {
  return `/api/projects/${encodeURIComponent(id)}`;
}

/** Every project in the order of their names, or null before the first load. */
export function useProjects(): Project[] | null {
  return useLoadedProjects().data;
}

/** The same with whether the server has the request. */
export function useLoadedProjects(): Loaded<Project[]> {
  return useLoaded<Project[]>("/api/projects", (change) => change.what === "project");
}

/** Every project, those in the archive too. */
export function useEveryProject(): Loaded<Project[]> {
  const path = "/api/projects?archived=true";
  return useLoaded<Project[]>(path, (change) => change.what === "project");
}

/**
 * The projects with how each one stands, in the order of their names, or null
 * before the first load. The server filters by state and by a part of the name
 * or the description, and it counts what each state would show. Without a state
 * the archived projects are left out.
 */
export function useProjectList(
  state: ProjectInList["standing"] | null,
  text: string,
): Loaded<ProjectList> {
  const asked = new URLSearchParams();
  if (state !== null) asked.set("state", state);
  if (text !== "") asked.set("text", text);
  const query = asked.toString();
  // A run, a question and a command all change how a project stands.
  return useLoaded<ProjectList>(
    `/api/overview/projects${query === "" ? "" : `?${query}`}`,
    () => true,
  );
}

/** One project. Without an id there is none to load. */
export function useProject(id: string | null): Loaded<Project> {
  return useLoaded<Project>(
    id === null ? null : apiPathOfProject(id),
    (change) => change.what === "project" && change.project_id === id,
  );
}

/** The threads of a project, the newest first. */
export function useThreads(projectId: string): Loaded<Thread[]> {
  // The end of a run can hold the line of a thread or give it a branch.
  return useLoaded<Thread[]>(
    `${apiPathOfProject(projectId)}/threads`,
    (change) => change.what !== "project" && change.project_id === projectId,
  );
}

/** Which threads of a project a page asks for. */
export interface ThreadFilter {
  /**
   * Null for every state. `outside` are the threads whose work the start of the
   * project lacks, the open ones among them whose result stayed out.
   */
  state: "open" | "closed" | "working" | "waiting" | "outside" | null;
  /** Null for anyone. */
  openedBy: "person" | "coordinator" | null;
  /** A part of the title. Empty for any title. */
  title: string;
}

function useSomeThreads(
  projectId: string,
  filter: Partial<ThreadFilter>,
  most: number,
  options?: Options<ThreadPage>,
): Loaded<ThreadPage> {
  const asked = new URLSearchParams();
  if (filter.state != null) asked.set("state", filter.state);
  if (filter.openedBy != null) asked.set("opened_by", filter.openedBy);
  if (filter.title !== undefined && filter.title !== "") asked.set("title", filter.title);
  asked.set("most", String(most));
  // The end of a run and a question change how a thread stands.
  return useLoaded<ThreadPage>(
    `${apiPathOfProject(projectId)}/threads/page?${asked.toString()}`,
    (change) => change.what !== "project" && change.project_id === projectId,
    options,
  );
}

/**
 * The threads of a project under a filter, the newest first and at least `most` when there
 * are as many, or null before the first load. The console is not among them. The server
 * filters, and it counts what each filter would show.
 */
export function useThreadPage(
  projectId: string,
  filter: ThreadFilter,
  most: number,
): Loaded<ThreadPage> {
  return useSomeThreads(projectId, filter, most, { read: readSomeThreads });
}

/**
 * Some of the threads whose work the start of a project lacks, the newest first, or
 * null before the first load. The counts say how many there are.
 */
export function useThreadsOutside(projectId: string, most: number): ThreadPage | null {
  return useSomeThreads(projectId, { state: "outside" }, most).data;
}

/** How many threads of a project are open, work and wait, or null before the load. */
export function useThreadCounts(projectId: string): ThreadPage["by_state"] | null {
  return useSomeThreads(projectId, {}, 1, { keep: true }).data?.by_state ?? null;
}

/** The threads of a project that stand beside its console. */
export interface ThreadsAtWork {
  waiting: ThreadInPage[];
  working: ThreadInPage[];
  open: ThreadInPage[];
  counts: ThreadPage["by_state"];
}

/**
 * The threads that wait for a person, that work and that are open, at most so many of
 * each and the newest first, or null before the first load. A thread can fit more than
 * one of the three. The counts say how many threads of the project fit each state.
 */
export function useThreadsAtWork(projectId: string, most: number): Loaded<ThreadsAtWork> {
  const waiting = useSomeThreads(projectId, { state: "waiting" }, most);
  const working = useSomeThreads(projectId, { state: "working" }, most);
  const open = useSomeThreads(projectId, { state: "open" }, most);
  const unknown = waiting.unknown || working.unknown || open.unknown;
  if (waiting.data === null || working.data === null || open.data === null) {
    return { data: null, unknown };
  }
  const data = {
    waiting: waiting.data.threads,
    working: working.data.threads,
    open: open.data.threads,
    counts: open.data.by_state,
  };
  return { data, unknown };
}

export async function enterProject(project: NewProject): Promise<Project> {
  const answer = await post("/api/projects", project);
  return (await answer.json()) as Project;
}

/** The most characters of the instructions, by the contract of the server. */
export const MAX_INSTRUCTIONS = 4_000;
/** The most characters of the memory that a project lets go along with a task, of each sort. */
export const MAX_PART_OF_TASK = 20_000;

export async function changeProject(id: string, change: ProjectChange) {
  await post(apiPathOfProject(id), change, "PATCH");
}

/** Store the credential for the remote, in place of an older one. */
export async function setCredential(id: string, credential: NewCredential) {
  await post(`${apiPathOfProject(id)}/credential`, credential, "PUT");
}

export async function removeCredential(id: string) {
  await post(`${apiPathOfProject(id)}/credential`, undefined, "DELETE");
}

/** Put a project into the archive. The server refuses while it has open work. */
/** The credential for the remote goes with it. Only the owner can do this. */
export async function handProjectOver(id: string, userId: string) {
  await post(`${apiPathOfProject(id)}/owner`, { user_id: userId }, "PUT");
}

export async function archiveProject(id: string) {
  await post(`${apiPathOfProject(id)}/archive`);
}

/** Take a project back from the archive, under another name when its own is taken. */
export async function takeBackProject(id: string, name?: string) {
  await post(`${apiPathOfProject(id)}/take-back`, name === undefined ? undefined : { name });
}

export async function openThread(projectId: string, title: string): Promise<Thread> {
  const answer = await post(`${apiPathOfProject(projectId)}/threads`, { title });
  return (await answer.json()) as Thread;
}

/** The address that hands every result of a project out as one archive. */
export function downloadOfResultsAddress(projectId: string): string {
  return `/api/projects/${encodeURIComponent(projectId)}/results/download`;
}

/** The address that hands a project out as one archive. */
export function downloadAddress(projectId: string): string {
  return `/api/projects/${encodeURIComponent(projectId)}/download`;
}
