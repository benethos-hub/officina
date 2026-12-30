// The projects and their threads.

import { post } from "../api/post";
import type {
  Change,
  NewCredential,
  NewProject,
  Project,
  ProjectChange,
  ProjectInList,
  ProjectList,
  Run,
  Thread,
  ThreadPage,
} from "../api/types";
import { useLoaded } from "./loaded";
import type { Loaded } from "./loaded";

function pathOf(id: string): string {
  return `/api/projects/${encodeURIComponent(id)}`;
}

/** Every project in the order of their names, or null before the first load. */
export function useProjects(): Project[] | null {
  return useLoaded<Project[]>("/api/projects", (change) => change.what === "project")
    .data;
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
): ProjectList | null {
  const asked = new URLSearchParams();
  if (state !== null) asked.set("state", state);
  if (text !== "") asked.set("text", text);
  const query = asked.toString();
  // A run, a question and a command all change how a project stands.
  return useLoaded<ProjectList>(
    `/api/overview/projects${query === "" ? "" : `?${query}`}`,
    () => true,
  ).data;
}

export function useProject(id: string): Loaded<Project> {
  return useLoaded<Project>(
    pathOf(id),
    (change) => change.what === "project" && change.project_id === id,
  );
}

/** The threads of a project, the newest first. */
export function useThreads(projectId: string): Thread[] | null {
  // The end of a run can hold the line of a thread or give it a branch.
  return useLoaded<Thread[]>(
    `${pathOf(projectId)}/threads`,
    (change) => change.what !== "project" && change.project_id === projectId,
  ).data;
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

interface Part {
  /** The id of the last thread that the page has. The part begins behind it. */
  after?: string | undefined;
  most?: number;
}

function pathOfThreads(projectId: string, filter: Partial<ThreadFilter>, part: Part) {
  const asked = new URLSearchParams();
  if (filter.state != null) asked.set("state", filter.state);
  if (filter.openedBy != null) asked.set("opened_by", filter.openedBy);
  if (filter.title !== undefined && filter.title !== "") asked.set("title", filter.title);
  if (part.after !== undefined) asked.set("after", part.after);
  if (part.most !== undefined) asked.set("most", String(part.most));
  const query = asked.toString();
  return `${pathOf(projectId)}/threads/page${query === "" ? "" : `?${query}`}`;
}

function useThreadsAt(projectId: string, path: string, keep = false): ThreadPage | null {
  // The end of a run and a question change how a thread stands.
  return useLoaded<ThreadPage>(
    path,
    (change) => change.what !== "project" && change.project_id === projectId,
    { keep },
  ).data;
}

/**
 * One page of the threads of a project under a filter, the newest first, or null
 * before the first load. The console is not among them. The server filters, and
 * it counts what each filter would show.
 */
export function useThreadPage(
  projectId: string,
  filter: ThreadFilter,
  after?: string,
): ThreadPage | null {
  return useThreadsAt(projectId, pathOfThreads(projectId, filter, { after }));
}

/**
 * Some of the threads whose work the start of a project lacks, the newest first, or
 * null before the first load. The counts say how many there are.
 */
export function useThreadsOutside(projectId: string, most: number): ThreadPage | null {
  return useThreadsAt(projectId, pathOfThreads(projectId, { state: "outside" }, { most }));
}

/** How many threads of a project are open, work and wait, or null before the load. */
export function useThreadCounts(projectId: string): ThreadPage["by_state"] | null {
  const page = useThreadsAt(projectId, pathOfThreads(projectId, {}, { most: 1 }), true);
  return page?.by_state ?? null;
}

/** The runs of all threads of a project, the newest first. */
export function useRunsOfProject(projectId: string): Run[] | null {
  return useLoaded<Run[]>(
    `/api/runs?project=${encodeURIComponent(projectId)}`,
    (change: Change) => change.what === "run" && change.project_id === projectId,
  ).data;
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
  await post(pathOf(id), change, "PATCH");
}

/** Store the credential for the remote, in place of an older one. */
export async function setCredential(id: string, credential: NewCredential) {
  await post(`${pathOf(id)}/credential`, credential, "PUT");
}

export async function removeCredential(id: string) {
  await post(`${pathOf(id)}/credential`, undefined, "DELETE");
}

/** Put a project into the archive. The server refuses while it has open work. */
export async function archiveProject(id: string) {
  await post(`${pathOf(id)}/archive`);
}

/** Take a project back from the archive, under another name when its own is taken. */
export async function takeBackProject(id: string, name?: string) {
  await post(`${pathOf(id)}/take-back`, name === undefined ? undefined : { name });
}

export async function openThread(projectId: string, title: string): Promise<Thread> {
  const answer = await post(`${pathOf(projectId)}/threads`, { title });
  return (await answer.json()) as Thread;
}
