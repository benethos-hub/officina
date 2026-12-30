// The users of the server and the record, for an administrator.

import { USERS_PATH } from "../api/users";
import type { Account, SignInPage } from "../api/users";
import { useLoaded } from "./loaded";
import type { Loaded } from "./loaded";
import { readSomeSignIns } from "./pages";

/** The server tells no change of a user. A page loads them again after its own changes. */
const never = () => false;

/** All users. `stand` is another one after each change of the page. */
export function useAccounts(stand: number): Loaded<{ users: Account[] }> {
  return useLoaded<{ users: Account[] }>(USERS_PATH, never, { stand });
}

/** The newest entries of the record: of one user, or of all. */
export function useSignIns(
  userId: string | undefined,
  most: number,
  stand: number,
): Loaded<SignInPage> {
  const asked = new URLSearchParams();
  if (userId !== undefined) asked.set("user", userId);
  asked.set("most", String(most));
  return useLoaded<SignInPage>(`/api/sign-ins?${asked.toString()}`, never, {
    stand,
    read: readSomeSignIns,
  });
}
