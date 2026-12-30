// The files of a project.

import { post, postBytes } from "../api/post";
import type { ProjectFile } from "../api/types";
import { useLoaded } from "./loaded";

/** The most bytes of one file, by the contract of the server. */
export const MAX_FILE = 20_000_000;
/** The most bytes of all versions of all files of a project together. */
export const MAX_ALL = 1_000_000_000;

function pathOf(projectId: string, name?: string): string {
  const files = `/api/projects/${encodeURIComponent(projectId)}/files`;
  return name === undefined ? files : `${files}/${encodeURIComponent(name)}`;
}

/** The newest version of each file, by name, or null before the first load. */
export function useFiles(projectId: string): ProjectFile[] | null {
  return useFilesAt(projectId, pathOf(projectId));
}

/** How many files a project has, or null before the first load. */
export function useCountOfFiles(projectId: string): number | null {
  return useFilesAt(projectId, pathOf(projectId), true)?.length ?? null;
}

/** Every version of one file, the newest first, or null before the first load. */
export function useVersions(projectId: string, name: string): ProjectFile[] | null {
  return useFilesAt(projectId, pathOf(projectId, name));
}

function useFilesAt(projectId: string, path: string, keep = false): ProjectFile[] | null {
  // A change of the files arrives as a change of their project.
  return useLoaded<ProjectFile[]>(
    path,
    (change) => change.what === "project" && change.project_id === projectId,
    { keep },
  ).data;
}

/** The address that hands one version of a file out as a download. */
export function contentAddress(projectId: string, file: ProjectFile): string {
  return `${pathOf(projectId, file.name)}/content?version=${String(file.version)}`;
}

/** Save a file under a name. A name that exists gets its next version. */
export async function saveFile(projectId: string, name: string, content: Blob) {
  await postBytes(pathOf(projectId, name), content);
}

/** Remove a file with all its versions. */
export async function removeFile(projectId: string, name: string) {
  await post(pathOf(projectId, name), undefined, "DELETE");
}
