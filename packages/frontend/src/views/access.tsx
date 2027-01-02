// Whether an act is shown to the one who reads the page. A page view wraps its content in
// `AccessTo`, and a module with an act asks here. Outside of it nobody may do anything, so
// that a view that forgets it shows too little and not too much.

import { createContext, use } from "react";
import type { ReactNode } from "react";

import type { Chat, NamedUser, Project } from "../api/types";
import { NoField } from "../blocks/History";
import { usePersons } from "./persons";

/** What the one who asks is at a project or at a chat. */
export type Access = "owner" | "write" | "read";

/** To let the agents there work, or to change the project or the chat itself. */
export type Act = "operate" | "own";

// S4a: the server names the access with each project and each chat. Then `useAccessOf`
// reads it there, and this context goes.
export const AccessNotSentYet = createContext<Access>("owner");

/** Reads the access at a project or a chat. Nothing else does. */
function useAccessOf(): (at: Project | Chat) => Access {
  const notSent = use(AccessNotSentYet);
  return (at) => ("access" in at ? at.access : notSent); // S4a: at.access
}

function lets(access: Access, act: Act): boolean {
  return act === "own" ? access === "owner" : access !== "read";
}

interface Here {
  access: Access;
  what: "project" | "chat";
  owner: NamedUser | null;
}

const Place = createContext<Here | null>(null);

interface AccessToProps {
  /** Null while it loads. Nobody may do anything then. */
  at: Project | Chat | null;
  children: ReactNode;
}

/** Let what stands inside ask for the acts of a project or of a chat. */
export function AccessTo({ at, children }: AccessToProps) {
  const accessOf = useAccessOf();
  return <Place value={at === null ? null : hereAt(at, accessOf(at))}>{children}</Place>;
}

function hereAt(at: Project | Chat, access: Access): Here {
  return "owner" in at
    ? { access, what: "project", owner: at.owner }
    : { access, what: "chat", owner: at.opened_by_user };
}

const ALL: Here = { access: "owner", what: "project", owner: null };

/**
 * For what stands inside, every act is shown. That is so where the server gives only what
 * the one who asks may act on, and where a text begins something new.
 */
export function MayDoAll({ children }: { children: ReactNode }) {
  return <Place value={ALL}>{children}</Place>;
}

/** Whether the one who reads the page may do it here. */
export function useMay(act: Act): boolean {
  const here = use(Place);
  return here !== null && lets(here.access, act);
}

/** The same for each of several projects, for a choice among them. */
export function useMayAt(): (at: Project, act: Act) => boolean {
  const accessOf = useAccessOf();
  return (at, act) => lets(accessOf(at), act);
}

interface MayProps {
  act: Act;
  /** What stands there for one who may not. */
  otherwise?: ReactNode;
  children: ReactNode;
}

/** An act, shown to one who may do it. */
export function May({ act, otherwise = null, children }: MayProps) {
  return useMay(act) ? children : otherwise;
}

/** In the place of a text field, for one who only reads. */
export function OnlyReading() {
  const here = use(Place);
  const { first } = usePersons();
  if (here === null) return null;
  return (
    <NoField>
      You can read this {here.what}. {first(here.owner)} owns it.
    </NoField>
  );
}
