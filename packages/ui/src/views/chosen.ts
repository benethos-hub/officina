// The project that the bar belongs to. It is the one of the page that is open,
// and on a page above the projects the one that was open last.

import { useEffect, useSyncExternalStore } from "react";

import { keep, useKept } from "./kept";

const KEPT = "agent-xt-project";

/** Where the page that is open belongs. */
interface Place {
  /** Its project, or null on a page without one. */
  project: string | null;
  /** The page is of the coordinator. It belongs to the console and not to the threads. */
  ofConsole: boolean;
}

const NOWHERE: Place = { project: null, ofConsole: false };
let open = NOWHERE;
const listeners = new Set<() => void>();

function show(next: Place) {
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
export function useProjectOfPage(id: string | null, ofConsole = false) {
  useEffect(() => {
    if (id === null) return undefined;
    keep(KEPT, id);
    show({ project: id, ofConsole });
    return () => {
      show(NOWHERE);
    };
  }, [id, ofConsole]);
}

interface Chosen {
  /** The project of the bar, or null before a person opened one. */
  chosen: string | null;
  /** The project of the page that is open. */
  open: string | null;
  ofConsole: boolean;
}

export function useChosenProject(): Chosen {
  const { project, ofConsole } = useSyncExternalStore(listen, () => open);
  const kept = useKept(KEPT);
  return { chosen: project ?? kept, open: project, ofConsole };
}
