// The projects and their threads.

import { post } from "../api/post";
import type {
  Change,
  NewCredential,
  NewProject,
  Project,
  ProjectChange,
  Run,
  Thread,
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
 * Every project with the archived ones among them, or null before the first
 * load and at a server that knows no archive.
 */
export function useProjectsWithArchive(): Project[] | null {
  return useLoaded<Project[]>(
    "/api/projects?archived=true",
    (change) => change.what === "project",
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
