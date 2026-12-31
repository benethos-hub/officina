// The pack of a repository, which comes along in the archive of its project.

import { post } from "./post";
import type { components } from "./schema";

/** An entry of the repository that is not in the pack, and what it is. */
export type LeftOut = components["schemas"]["LeftOut"];
/** What the server knows of the newest pack of a project. */
export type RepositoryPack = components["schemas"]["RepositoryPack"];

/**
 * A file in a folder of the pack. The description of the API does not have this form and
 * the next one yet. They stand here as the server gives them.
 */
export interface RepositoryFile {
  /** The name without its folder. */
  name: string;
  kind: string;
  /** In bytes. */
  size: number;
  /** A link of the repository. The server hands none out. */
  link: boolean;
}

/** One level of a folder of the pack, and the commit that was packed. */
export interface RepositoryFolder {
  commit: string;
  committed_at: string;
  /** Null when no branch was checked out. */
  branch: string | null;
  /** The folder from the top, with `/` between its parts. Empty for the top. */
  path: string;
  /** The names of the folders in it. */
  folders: string[];
  files: RepositoryFile[];
  /** How many entries the server did not name. */
  more: number;
}

export function packPath(projectId: string): string {
  return `/api/projects/${encodeURIComponent(projectId)}/repository-pack`;
}

/** Have a worker pack the repository. One that waits or is being packed stays the same. */
export async function askForPack(projectId: string) {
  await post(packPath(projectId));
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
