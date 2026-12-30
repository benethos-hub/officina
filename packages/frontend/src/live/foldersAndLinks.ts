// The folders and the links of a project. Each of them is changed by a request of its own.
// So a page that is open for long does not undo what the coordinator did meanwhile.

import { post } from "../api/post";
import type { ProjectLink } from "../api/types";

function pathOf(projectId: string, kind: "folders" | "links", name?: string): string {
  const all = `/api/projects/${encodeURIComponent(projectId)}/${kind}`;
  return name === undefined ? all : `${all}/${encodeURIComponent(name)}`;
}

/** Name one more folder at the workers that the agents read. */
export async function addFolder(projectId: string, name: string) {
  await post(pathOf(projectId, "folders"), { name });
}

/** Take a folder away from the agents. It stays at the workers. */
export async function removeFolder(projectId: string, name: string) {
  await post(pathOf(projectId, "folders", name), undefined, "DELETE");
}

/** Name one more page that the agents read. */
export async function addLink(projectId: string, link: ProjectLink) {
  await post(pathOf(projectId, "links"), link);
}

/** Change the link of a name. The link can get another name. */
export async function changeLink(projectId: string, name: string, link: ProjectLink) {
  await post(pathOf(projectId, "links", name), link, "PUT");
}

export async function removeLink(projectId: string, name: string) {
  await post(pathOf(projectId, "links", name), undefined, "DELETE");
}
