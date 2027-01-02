// Who has access to a chat or a project, and the requests with which its owner changes
// that. The caller gives the address of the thing, as `/api/chats/<id>`.

import { post } from "../api/post";
import type { components } from "../api/schema";
import type { Change } from "../api/types";
import { apiPathOfChat } from "./chats";
import { useLoaded } from "./loaded";
import type { Loaded } from "./loaded";
import { apiPathOfProject } from "./projects";

export type Access = components["schemas"]["Access"];

/** A user with an access. */
export type Member = components["schemas"]["Member"];

/**
 * Whether a change is news of the thing at an address. The server tells a given, changed or
 * ended access of a chat as news of a thread, and of a project as news of that project.
 */
function tellsOf(change: Change, at: string): boolean {
  if (change.what === "thread") {
    return change.thread_id !== null && apiPathOfChat(change.thread_id) === at;
  }
  if (change.what !== "project" || change.project_id === null) return false;
  return apiPathOfProject(change.project_id) === at;
}

/**
 * The users with an access, in the order of their names. A card gives a new `stand` after
 * its own changes, also after one that was refused.
 */
export function useMembers(at: string, stand: number): Loaded<{ members: Member[] }> {
  const concerns = (change: Change) => tellsOf(change, at);
  return useLoaded<{ members: Member[] }>(`${at}/members`, concerns, { stand });
}

/** Give a user an access, or another one than before. */
export async function giveAccess(at: string, userId: string, access: Access): Promise<void> {
  await post(`${at}/members/${userId}`, { access }, "PUT");
}

export async function endAccess(at: string, userId: string): Promise<void> {
  await post(`${at}/members/${userId}`, undefined, "DELETE");
}
