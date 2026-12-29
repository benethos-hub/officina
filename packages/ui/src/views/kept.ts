// What the browser keeps for a person, as the choice of the colours.

import { useSyncExternalStore } from "react";

const listeners = new Set<() => void>();

function listen(listener: () => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

/** Keep a value under a name. Null takes it away. */
export function keep(place: string, value: string | null) {
  if (value === null) localStorage.removeItem(place);
  else localStorage.setItem(place, value);
  for (const listener of listeners) listener();
}

/** What is kept under a name, or null. Every part of the page that reads it follows. */
export function useKept(place: string): string | null {
  return useSyncExternalStore(listen, () => localStorage.getItem(place));
}
