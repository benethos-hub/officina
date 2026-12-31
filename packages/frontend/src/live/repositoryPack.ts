// The pack of the repository of a project.

import { packPath } from "../api/repositoryPack";
import type { RepositoryPack } from "../api/repositoryPack";
import { ask } from "../api/ask";
import { useLoaded } from "./loaded";

/** What the server said. It can say that there is no pack. */
interface Said {
  pack: RepositoryPack | null;
}

/**
 * The newest pack of a project, or null as long as nobody knows. A server of an earlier
 * version packs no repository, and it stays null there. Without a project nothing is asked.
 */
export function useRepositoryPack(projectId: string | null, stand: number): Said | null {
  return useLoaded<Said>(
    projectId === null ? null : packPath(projectId),
    (change) => change.what === "project" && change.project_id === projectId,
    { stand, read: readPack },
  ).data;
}

async function readPack(path: string, signal: AbortSignal): Promise<Said | null> {
  const answer = await ask(path, { signal });
  if (answer.status === 404) return null;
  if (!answer.ok) throw new Error("The server did not give it.");
  return { pack: (await answer.json()) as RepositoryPack | null };
}
