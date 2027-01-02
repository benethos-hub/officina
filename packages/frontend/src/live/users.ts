// The users of the server and the record, for an administrator. The names of the active
// users are for everybody.

import { ACTIVE_USERS_PATH, USERS_PATH } from "../api/users";
import type { Account, ActiveUser, SignInPage } from "../api/users";
import { useLoaded } from "./loaded";
import type { Loaded } from "./loaded";
import { readSomeSignIns } from "./pages";

/** The server tells no change of a user. A page loads them again after its own changes. */
const never = () => false;

/** All users. `stand` is another one after each change of the page. */
export function useAccounts(stand: number): Loaded<{ users: Account[] }> {
  return useLoaded<{ users: Account[] }>(USERS_PATH, never, { stand });
}

/** The names of the active users, or null before the first load. */
export function useActiveUsers(): ActiveUser[] | null {
  return useLoaded<{ users: ActiveUser[] }>(ACTIVE_USERS_PATH, never).data?.users ?? null;
}

/** Whose entries: those of all, the own ones, or those of the user with an id. */
export type Whose = "all" | "own" | { id: string };

/** The newest entries of the record. Only an administrator gets more than the own ones. */
export function useSignIns(of: Whose, most: number, stand: number): Loaded<SignInPage> {
  const asked = new URLSearchParams();
  if (typeof of === "object") asked.set("user", of.id);
  asked.set("most", String(most));
  const record = of === "own" ? "/api/me/sign-ins" : "/api/sign-ins";
  return useLoaded<SignInPage>(`${record}?${asked.toString()}`, never, {
    stand,
    read: readSomeSignIns,
  });
}
