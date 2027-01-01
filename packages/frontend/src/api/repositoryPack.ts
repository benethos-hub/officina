// The pack of a repository, which comes along in the archive of its project.

import { post } from "./post";
import type { components } from "./schema";

/** An entry of the repository that is not in the pack, and what it is. */
export type LeftOut = components["schemas"]["LeftOut"];
/** A state of the repository that a person chooses: a branch, a tag or a commit. */
export type WantedState = components["schemas"]["WantedState"];
/** The branches and the tags that a worker found, and when it did. */
export type StatesToChoose = components["schemas"]["StatesToChoose"];
/** What the server knows of the newest pack of a project. */
export type RepositoryPack = components["schemas"]["RepositoryPack"];

/** A file in a folder of the pack. The server hands out no link of the repository. */
export type RepositoryFile = components["schemas"]["RepositoryFile"];
/**
 * One level of a folder of the pack, and the commit that was packed. The path is empty for
 * the top. `more` counts the entries that the server did not name.
 */
export type RepositoryFolder = components["schemas"]["RepositoryFolder"];

export function packPath(projectId: string): string {
  return `/api/projects/${encodeURIComponent(projectId)}/repository-pack`;
}

/**
 * Have a worker pack the repository. One that waits or is being packed stays the same.
 * Without a state it is the one at which a new thread would start.
 */
export async function askForPack(projectId: string, wanted: WantedState | null = null) {
  await post(packPath(projectId), wanted ?? undefined);
}

/**
 * The address that hands the pack of one commit out as an archive. The server gives it only
 * while that commit is the one that is packed.
 */
export function contentOfPackAddress(projectId: string, commit: string): string {
  return `${packPath(projectId)}/content?${new URLSearchParams({ commit }).toString()}`;
}

/** One level of a folder of the pack. The empty path is the top. */
export function folderOfPackPath(projectId: string, path: string): string {
  const where = path === "" ? "" : `?${new URLSearchParams({ path }).toString()}`;
  return `${packPath(projectId)}/folder${where}`;
}

/**
 * The address of one file of the pack, to look at and to download. It names the commit, so
 * the same address always gives the same bytes.
 */
export function fileOfPackAddress(projectId: string, path: string, commit: string): string {
  return `${packPath(projectId)}/file?${new URLSearchParams({ path, commit }).toString()}`;
}
