// The pack of a repository, which comes along in the archive of its project.

import { post } from "./post";
import type { components } from "./schema";

/** An entry of the repository that is not in the pack, and what it is. */
export type LeftOut = components["schemas"]["LeftOut"];
/** What the server knows of the newest pack of a project. */
export type RepositoryPack = components["schemas"]["RepositoryPack"];

export function packPath(projectId: string): string {
  return `/api/projects/${encodeURIComponent(projectId)}/repository-pack`;
}

/** Have a worker pack the repository. One that waits or is being packed stays the same. */
export async function askForPack(projectId: string) {
  await post(packPath(projectId));
}
