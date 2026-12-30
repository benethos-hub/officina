// The files of a project.

import { post, postBytes } from "../api/post";
import type { Change, FilePage, FileSide, Project, ProjectFile } from "../api/types";
import { useLoaded } from "./loaded";
import type { Options } from "./loaded";

/** The most bytes of one file, by the contract of the server. */
export const MAX_FILE = 20_000_000;
/** The most bytes of all versions of all files of a project together. */
export const MAX_ALL = 1_000_000_000;

function pathOf(projectId: string, name?: string): string {
  const files = `/api/projects/${encodeURIComponent(projectId)}/files`;
  return name === undefined ? files : `${files}/${encodeURIComponent(name)}`;
}

/**
 * On which side a file stands. The first save of a name decides that. A server of an
 * earlier version does not say it, and who saved the newest version is the best guess then.
 */
export function sideOf(file: ProjectFile): FileSide {
  return file.belongs_to ?? (file.run_id === null ? "attachments" : "results");
}

/** The newest version of each file of both sides, by name, or null before the first load. */
export function useFiles(projectId: string): ProjectFile[] | null {
  return useFilesAt(projectId, pathOf(projectId));
}

/** The path of the files of one side. They come in pages. */
function pathOfSide(projectId: string, side: FileSide): string {
  return `/api/projects/${encodeURIComponent(projectId)}/${side}`;
}

/**
 * How many files a project has on one side, or null before the first load. The number at a
 * tab begins with the one that was there last. See `keep`.
 */
export function useCountOfFiles(
  projectId: string,
  side: FileSide,
  options?: Pick<Options<FilePage>, "keep">,
): number | null {
  // The least that the server gives is one file. It counts all of them.
  const path = `${pathOfSide(projectId, side)}?most=1`;
  return useLoaded<FilePage>(path, ofProject(projectId), options).data?.total ?? null;
}

/**
 * How many files of a person, links and folders a project has, or null before the first
 * load of the number of files.
 */
export function useCountOfAttachments(project: Project): number | null {
  const { id, links = [], folders = [] } = project;
  const files = useCountOfFiles(id, "attachments", { keep: true });
  return files === null ? null : files + links.length + folders.length;
}

/** Every version of one file, the newest first, or null before the first load. */
export function useVersions(projectId: string, name: string): ProjectFile[] | null {
  return useFilesAt(projectId, pathOf(projectId, name));
}

/**
 * The newest version of the file with this name, on either side. Undefined when there is none
 * and as long as the server did not answer. Without a name nothing is asked.
 */
export function useFileNamed(projectId: string, name: string | null): ProjectFile | undefined {
  const path = name === null ? null : pathOf(projectId, name);
  const { data, unknown } = useLoaded<ProjectFile[]>(path, ofProject(projectId));
  const newest = unknown ? undefined : data?.[0];
  // What was loaded for another name stays until the answer is there.
  return newest?.name === name ? newest : undefined;
}

function useFilesAt(projectId: string, path: string): ProjectFile[] | null {
  return useLoaded<ProjectFile[]>(path, ofProject(projectId)).data;
}

/** A change of the files arrives as a change of their project. */
function ofProject(projectId: string) {
  return (change: Change) => change.what === "project" && change.project_id === projectId;
}

/** The address that hands one version of a file out as a download. */
export function contentAddress(projectId: string, file: ProjectFile): string {
  return `${pathOf(projectId, file.name)}/content?version=${String(file.version)}`;
}

/**
 * The address under which a page shows a version of a file. A browser shows an address that
 * it knows without asking again. A name that was removed begins with version 1 once more,
 * so the time of saving tells the two apart.
 */
export function lookAddress(projectId: string, file: ProjectFile): string {
  return `${contentAddress(projectId, file)}&saved=${encodeURIComponent(file.saved_at)}`;
}

/**
 * Save a file under a name. A name that exists gets its next version. The server refuses
 * it when the name belongs to the other side.
 */
export async function saveFile(
  projectId: string,
  name: string,
  content: Blob,
  side: FileSide,
) {
  await postBytes(`${pathOf(projectId, name)}?belongs_to=${side}`, content);
}

/** Remove a file with all its versions. */
export async function removeFile(projectId: string, name: string) {
  await post(pathOf(projectId, name), undefined, "DELETE");
}
