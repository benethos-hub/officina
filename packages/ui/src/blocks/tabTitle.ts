// The title of the tab of the browser: what waits for a person first, then the page.

import { useEffect, useSyncExternalStore } from "react";

const PRODUCT = "agent-xt";

interface Shown {
  name: string;
  /** The part whose waiting things count, as a project. Null counts all. */
  within: string | null;
}

const NOTHING: Shown = { name: "", within: null };
let shown = NOTHING;
const listeners = new Set<() => void>();

function show(next: Shown) {
  shown = next;
  for (const listener of listeners) listener();
}

function listen(listener: () => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

/** Build the title. A count of zero is left out, and so is a page without a name. */
export function titleOf(name: string, waiting: number): string {
  const title = name === "" ? PRODUCT : `${name} - ${PRODUCT}`;
  return waiting > 0 ? `(${String(waiting)}) ${title}` : title;
}

/**
 * Name the page in the tab while the component that calls this is shown.
 *
 * `within` names the part whose waiting things the tab counts. A page of a project
 * gives the id of its project. A page above the projects gives nothing.
 */
export function useTabName(name: string, within: string | null = null) {
  useEffect(() => {
    show({ name, within });
    return () => {
      show(NOTHING);
    };
  }, [name, within]);
}

/**
 * Keep the title of the tab. The frame calls this once.
 *
 * `count` says how much waits for a person within a part, and in all for null.
 */
export function useTabTitle(count: (within: string | null) => number) {
  const { name, within } = useSyncExternalStore(listen, () => shown);
  const waiting = count(within);
  useEffect(() => {
    document.title = titleOf(name, waiting);
  }, [name, waiting]);
}
