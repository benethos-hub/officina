// The project that the bar belongs to. It is the one of the page that is open,
// and on a page above the projects the one that was open last.

import { useEffect, useSyncExternalStore } from "react";

import { keep, useKept } from "./kept";

const PLACE = "agent-xt-project";

/** The project of the page that is open, or null on a page without one. */
let open: string | null = null;
const listeners = new Set<() => void>();

function show(next: string | null) {
  open = next;
  for (const listener of listeners) listener();
}

function listen(listener: () => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

/**
 * Say that the page which calls this belongs to a project.
 *
 * A page that learns its project from the server gives null until it knows.
 */
export function useProjectOfPage(id: string | null) {
  useEffect(() => {
    if (id === null) return undefined;
    keep(PLACE, id);
    show(id);
    return () => {
      show(null);
    };
  }, [id]);
}

interface Chosen {
  /** The project of the bar, or null before a person opened one. */
  chosen: string | null;
  /** The project of the page that is open. */
  open: string | null;
}

export function useChosenProject(): Chosen {
  const ofPage = useSyncExternalStore(listen, () => open);
  const kept = useKept(PLACE);
  return { chosen: ofPage ?? kept, open: ofPage };
}
