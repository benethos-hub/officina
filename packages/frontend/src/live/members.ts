// Who has access to a chat or a project, and the requests with which its owner changes
// that. The caller gives the address of the thing, as `/api/chats/<id>`.

import { post } from "../api/post";
import type { NamedUser } from "../api/types";
import { useLoaded } from "./loaded";
import type { Loaded } from "./loaded";

export type Access = "read" | "write";

/** A user with an access. Written by hand until the description of the API has it. */
export interface Member {
  user: NamedUser;
  access: Access;
  shared_at: string;
}

/** The server tells no change of an access. A card loads again after its own ones. */
const never = () => false;

/** The users with an access, in the order of their names. `stand` is new after a change. */
export function useMembers(at: string, stand: number): Loaded<{ members: Member[] }> {
  return useLoaded<{ members: Member[] }>(`${at}/members`, never, { stand });
}

/** Give a user an access, or another one than before. */
export async function giveAccess(at: string, userId: string, access: Access): Promise<void> {
  await post(`${at}/members/${userId}`, { access }, "PUT");
}

export async function endAccess(at: string, userId: string): Promise<void> {
  await post(`${at}/members/${userId}`, undefined, "DELETE");
}
