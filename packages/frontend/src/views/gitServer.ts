// Which product runs at the remote of a project, in words.

import type { GitServer, Project } from "../api/types";

export const GIT_SERVERS: Record<GitServer, string> = {
  forgejo: "Forgejo",
  gitea: "Gitea",
  gitlab: "GitLab",
  github: "GitHub",
};

/** What a person can name, each with its line in the choice. */
export const GIT_SERVER_CHOICES: [string, string][] = [
  ["", "not named"],
  ["forgejo", GIT_SERVERS.forgejo],
  ["gitea", GIT_SERVERS.gitea],
  ["github", GIT_SERVERS.github],
  // Nobody tried the way to GitLab at a real server yet.
  ["gitlab", `${GIT_SERVERS.gitlab} (not tried yet)`],
];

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
