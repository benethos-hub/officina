// What a person did last with the memory. A page says it where it was done, since what a
// person decides on goes away with the decision.

import { useSyncExternalStore } from "react";

interface Done {
  words: string;
  /** The points whose newest decision it was. Without one there is no way back. */
  points: number[];
  /** The address of the page where it was done. */
  address: string;
}

let last: Done | null = null;
const listeners = new Set<() => void>();

function set(done: Done | null) {
  last = done;
  for (const listener of listeners) listener();
}

function listen(listener: () => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

/** Say on this page what was done, and to which points a person can take it back. */
export function sayDone(words: string, points: number[] = []) {
  set({ words, points, address: window.location.hash });
}

export function forgetDone() {
  set(null);
}

/** What was done last on this page, or null. */
export function useDoneLast(): Done | null {
  const done = useSyncExternalStore(listen, () => last);
  return done?.address === window.location.hash ? done : null;
}
