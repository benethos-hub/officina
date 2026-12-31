// The pack of a repository, which comes along in the archive of its project.

import { post } from "./post";

/** An entry of the repository that is not in the pack, and what it is. */
export interface LeftOut {
  path: string;
  what: "repository" | "link" | "unsafe_name";
}

/** What the server knows of the newest pack of a project. */
export interface RepositoryPack {
  state: "waiting" | "packing" | "ready" | "failed";
  asked_at: string;
  changed_at: string;
  /** Null when no branch was checked out. */
  branch: string | null;
  /** This one, its time and the size are null until the pack is ready. */
  commit: string | null;
  committed_at: string | null;
  size: number | null;
  left_out: LeftOut[];
  /** How many others were left out that the list does not name. */
  more_left_out: number;
  /** Why there is none, in a sentence for a person. */
  reason: string | null;
  /** When the server deletes it. Null for one that is not ready. */
  gone_at: string | null;
}

export function packPath(projectId: string): string {
  return `/api/projects/${encodeURIComponent(projectId)}/repository-pack`;
}

/** Have a worker pack the repository. One that waits or is being packed stays the same. */
export async function askForPack(projectId: string) {
  await post(packPath(projectId));
}
