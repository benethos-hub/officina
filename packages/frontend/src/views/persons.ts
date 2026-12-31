import type { NamedUser } from "../api/types";
import { useUser } from "../live/session";
import { showHidden } from "./hidden";

/** The user at something that was done. An earlier version of the server leaves it out. */
export type Doer = NamedUser | null | undefined;

export interface Persons {
  /** Who it was, inside a sentence. Nobody is known for what is older than the users. */
  inside: (user: Doer) => string;
  /** The same as the first word of a sentence. */
  first: (user: Doer) => string;
  /** Another user than the one who reads the page. */
  isOther: (user: Doer) => user is NamedUser;
}

/** The one form in which every page names the person who did something. */
export function usePersons(): Persons {
  const own = useUser()?.id;
  function named(user: Doer, you: string, removed: string, unknown: string): string {
    if (user == null) return unknown;
    if (user.id === own) return you;
    return user.name === null ? removed : showHidden(user.name);
  }
  return {
    inside: (user) => named(user, "you", "a removed user", "a person"),
    first: (user) => named(user, "You", "A removed user", "A person"),
    isOther: (user): user is NamedUser => user != null && user.id !== own,
  };
}
