import type { NamedUser, Project } from "../api/types";
import { useEveryProject } from "../live/projects";
import { useUser } from "../live/session";
import { showHidden } from "./hidden";

/** The user at something that was done. Undefined where no step of an entry names one. */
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
  const own = useUser().id;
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

/**
 * The name of a project where others stand beside it. Two users can give theirs the same
 * one, so the project of another user says whose it is.
 */
export function choiceOf(
  { name, owner }: Pick<Project, "name" | "owner">,
  { inside, isOther }: Persons,
): string {
  return isOther(owner) ? `${name}, of ${inside(owner)}` : name;
}

/**
 * The same for a list that knows of a project its id and its name alone. Until the projects
 * are loaded the name stands for itself.
 */
export function useChoiceOf(): (id: string | null, name: string) => string {
  const persons = usePersons();
  const { data: projects } = useEveryProject();
  const owners = new Map(projects?.map(({ id, owner }) => [id, owner]));
  return (id, name) => {
    const owner = id === null ? undefined : owners.get(id);
    return owner === undefined ? name : choiceOf({ name, owner }, persons);
  };
}
