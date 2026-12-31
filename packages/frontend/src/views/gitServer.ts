// Which product runs at the remote of a project, in words.

import type { GitServer, Project } from "../api/types";

export const GIT_SERVERS: Record<GitServer, string> = {
  forgejo: "Forgejo",
  gitea: "Gitea",
  gitlab: "GitLab",
  github: "GitHub",
};

/** What a person can name. Nobody tried the way to GitLab at a real server yet. */
const OFFERED: GitServer[] = ["forgejo", "gitea", "github"];

/** The choices for a project. What it named before stays among them. */
export function choicesFor(named: GitServer | null): [string, string][] {
  const all = named === null || OFFERED.includes(named) ? OFFERED : [...OFFERED, named];
  return [["", "not named"], ...all.map((one): [string, string] => [one, GIT_SERVERS[one]])];
}

/** What naming the product does. */
export const ON_NAMING =
  "When a result is taken, it is pushed there with a request to merge. At GitHub the branch is pushed alone, and a person makes the request. Both need the credential. Without a name nothing is pushed for a result.";

/**
 * What runs at the remote of the project, or null where a taken result makes no request
 * to merge. A server of an earlier version makes none.
 */
export function requestsAt(project: Project): GitServer | null {
  if (project.repository === null || (project.remote ?? "") === "") return null;
  return project.git_server ?? null;
}
